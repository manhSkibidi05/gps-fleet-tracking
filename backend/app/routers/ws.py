import json

import jwt
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.core.database import SessionLocal
from app.core.security import decode_token
from app.models import Order, User
from app.services import gps_service
from app.services.ws_manager import manager

router = APIRouter(tags=["WebSocket"])


# ------------------------------------------------------------------ hàm hỗ trợ
def _auth_sync(token: str) -> tuple[int, str] | None:
    """Kiểm tra JWT; trả về (id người dùng, vai trò) hoặc None."""
    try:
        uid = int(decode_token(token)["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    with SessionLocal() as db:
        user = db.get(User, uid)
        if user is None or not user.is_active:
            return None
        return user.id, user.role


async def _reject(ws: WebSocket, code: int, detail: str) -> None:
    await ws.send_json({"type": "error", "detail": detail})
    await ws.close(code=code)


def _order_access_sync(order_id: int, uid: int, role: str):
    with SessionLocal() as db:
        order = db.get(Order, order_id)
        if order is None:
            return "notfound", None
        allowed = (role == "ADMIN" or (role == "CUSTOMER" and order.customer_id == uid)
                   or (role == "DRIVER" and order.driver_id == uid))
        return ("ok" if allowed else "forbidden"), order.driver_id


def _snapshot_position_sync(driver_id: int):
    with SessionLocal() as db:
        return gps_service.last_position(db, driver_id)


def _fleet_snapshot_sync():
    with SessionLocal() as db:
        return gps_service.fleet_live(db)


# ------------------------------------------------------------------ /ws/driver
@router.websocket("/ws/driver")
async def ws_driver(websocket: WebSocket, token: str = Query(default="")):
    """Tài xế gửi tọa độ liên tục. Bản tin: {"lng":..., "lat":..., "speed_kmh":..., "heading":..., "sent_at":...}"""
    await websocket.accept()
    auth = await run_in_threadpool(_auth_sync, token)
    if auth is None:
        return await _reject(websocket, 4401, "Token không hợp lệ hoặc đã hết hạn")
    driver_id, role = auth
    if role != "DRIVER":
        return await _reject(websocket, 4403, "Chỉ tài khoản tài xế mới được gửi GPS")

    await websocket.send_json({"type": "ready", "driver_id": driver_id})
    try:
        while True:
            text = await websocket.receive_text()
            try:
                data = gps_service_input(json.loads(text))
            except (ValueError, TypeError):
                await websocket.send_json({"type": "error", "detail": "Bản tin phải là JSON hợp lệ"})
                continue
            except ValidationError as e:
                errors = [{"field": ".".join(str(p) for p in err["loc"]), "msg": err["msg"]} for err in e.errors()]
                await websocket.send_json({"type": "error", "detail": "Dữ liệu không hợp lệ", "errors": errors})
                continue

            try:
                res = await run_in_threadpool(gps_service.process_gps_new_session, driver_id, data)
            except HTTPException as e:
                await websocket.send_json({"type": "error", "detail": e.detail})
                continue

            await websocket.send_json({"type": "ack", "id": res["id"], "order_id": res["order_id"],
                                       "sent_at": res["sent_at"],
                                       "alerts": [a["alert_type"] for a in res["alerts"]]})
            await manager.publish_location(gps_service.location_payload(res))
            for payload in gps_service.alert_payloads(res):
                await manager.publish_alert(payload)
    except WebSocketDisconnect:
        pass


def gps_service_input(raw):
    from app.schemas import GpsIn
    if not isinstance(raw, dict):
        raise TypeError("Bản tin phải là một đối tượng JSON")
    return GpsIn(**raw)


# ------------------------------------------------------------------ /ws/orders/{order_id}
@router.websocket("/ws/orders/{order_id}")
async def ws_order(websocket: WebSocket, order_id: int, token: str = Query(default="")):
    """Khách hàng của đơn (hoặc Admin, hoặc tài xế phụ trách) nhận vị trí tài xế theo thời gian thực."""
    await websocket.accept()
    auth = await run_in_threadpool(_auth_sync, token)
    if auth is None:
        return await _reject(websocket, 4401, "Token không hợp lệ hoặc đã hết hạn")
    uid, role = auth
    state, driver_id = await run_in_threadpool(_order_access_sync, order_id, uid, role)
    if state == "notfound":
        return await _reject(websocket, 4404, "Không tìm thấy đơn hàng")
    if state == "forbidden":
        return await _reject(websocket, 4403, "Không đủ quyền theo dõi đơn này")

    manager.watch_order(order_id, websocket)
    position = await run_in_threadpool(_snapshot_position_sync, driver_id) if driver_id else None
    await websocket.send_json({"type": "snapshot", "order_id": order_id, "driver_id": driver_id, "position": position})
    try:
        while True:
            await websocket.receive_text()          # giữ kết nối, phát hiện khi máy khách ngắt
    except WebSocketDisconnect:
        pass
    finally:
        manager.remove(websocket)


# ------------------------------------------------------------------ /ws/admin/fleet
@router.websocket("/ws/admin/fleet")
async def ws_admin_fleet(websocket: WebSocket, token: str = Query(default="")):
    """Admin nhận vị trí cả đội xe và các cảnh báo phát sinh."""
    await websocket.accept()
    auth = await run_in_threadpool(_auth_sync, token)
    if auth is None:
        return await _reject(websocket, 4401, "Token không hợp lệ hoặc đã hết hạn")
    if auth[1] != "ADMIN":
        return await _reject(websocket, 4403, "Chỉ Admin mới được giám sát đội xe")

    manager.add_admin(websocket)
    snapshot = await run_in_threadpool(_fleet_snapshot_sync)
    await websocket.send_json({"type": "snapshot", "data": snapshot})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.remove(websocket)
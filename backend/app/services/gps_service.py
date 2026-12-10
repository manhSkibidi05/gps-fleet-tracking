from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import Alert, Driver, GpsLog, Order, User
from app.services.trip_utils import compute_trip

ACTIVE = ("ASSIGNED", "ACCEPTED", "PICKED_UP", "DELIVERING")


# ------------------------------------------------------------------ hàm hỗ trợ
def _point(lng: float, lat: float):
    return func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326)


def _inside_boundary(db: Session, lng: float, lat: float) -> bool | None:
    """True/False: điểm có nằm trong ranh giới quận không. None: chưa có ranh giới trong CSDL."""
    if not db.scalar(text("SELECT COUNT(*) FROM district_boundary")):
        return None
    return bool(db.scalar(
        text("SELECT COALESCE(bool_or(ST_Within(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326), geom)), false) "
             "FROM district_boundary"),
        {"lng": lng, "lat": lat},
    ))


def _has_recent_open_alert(db: Session, driver_id: int, alert_type: str) -> bool:
    """Chống tràn cảnh báo: còn cảnh báo cùng loại chưa xử lý trong khoảng cooldown thì không tạo thêm."""
    since = datetime.now(timezone.utc) - timedelta(seconds=settings.alert_cooldown_seconds)
    n = db.scalar(select(func.count()).select_from(Alert).where(
        Alert.driver_id == driver_id, Alert.alert_type == alert_type,
        Alert.is_resolved.is_(False), Alert.created_at >= since))
    return bool(n)


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt is not None else None


# ------------------------------------------------------------------ xử lý một điểm GPS
def process_gps(db: Session, driver_id: int, data) -> dict:
    """Lưu điểm GPS, cập nhật vị trí hiện tại, kiểm tra ranh giới và tốc độ, sinh cảnh báo."""
    driver = db.get(Driver, driver_id)
    if driver is None:
        raise HTTPException(404, "Không tìm thấy hồ sơ tài xế")
    if driver.work_status == "OFFLINE":
        raise HTTPException(409, "Tài xế đang OFFLINE, hãy bật ONLINE trước khi gửi GPS")

    order_id = db.scalar(select(Order.id).where(Order.driver_id == driver_id, Order.status.in_(ACTIVE)).limit(1))
    log = GpsLog(driver_id=driver_id, order_id=order_id, location=_point(data.lng, data.lat),
                 speed_kmh=data.speed_kmh, heading=data.heading)
    db.add(log)
    driver.last_location = _point(data.lng, data.lat)
    driver.last_seen = func.now()

    wanted = []
    if _inside_boundary(db, data.lng, data.lat) is False:
        wanted.append("OUT_OF_BOUNDARY")
    if data.speed_kmh > settings.speed_limit_kmh:
        wanted.append("OVERSPEED")

    new_alerts = []
    for alert_type in wanted:
        if not _has_recent_open_alert(db, driver_id, alert_type):
            alert = Alert(driver_id=driver_id, alert_type=alert_type, location=_point(data.lng, data.lat),
                          speed_kmh=data.speed_kmh)
            db.add(alert)
            new_alerts.append(alert)

    name = db.scalar(select(User.full_name).where(User.id == driver_id))
    db.commit()
    db.refresh(log)
    for a in new_alerts:
        db.refresh(a)
    return {
        "id": log.id, "driver_id": driver_id, "driver_name": name, "order_id": order_id,
        "lng": data.lng, "lat": data.lat, "speed_kmh": data.speed_kmh, "heading": data.heading,
        "recorded_at": log.recorded_at, "sent_at": data.sent_at,
        "alerts": [{"id": a.id, "alert_type": a.alert_type} for a in new_alerts],
    }


def process_gps_new_session(driver_id: int, data) -> dict:
    """Dùng cho WebSocket: mỗi bản tin mở một phiên CSDL ngắn rồi đóng."""
    with SessionLocal() as db:
        return process_gps(db, driver_id, data)


def location_payload(res: dict) -> dict:
    """Bản tin phát cho khách hàng của đơn và Admin."""
    return {"type": "location", "driver_id": res["driver_id"], "driver_name": res["driver_name"],
            "order_id": res["order_id"], "lng": res["lng"], "lat": res["lat"],
            "speed_kmh": res["speed_kmh"], "heading": res["heading"],
            "recorded_at": iso(res["recorded_at"]), "sent_at": res["sent_at"],
            "alerts": [a["alert_type"] for a in res["alerts"]]}


def alert_payloads(res: dict) -> list[dict]:
    """Bản tin cảnh báo phát cho Admin."""
    return [{"type": "alert", "id": a["id"], "alert_type": a["alert_type"], "driver_id": res["driver_id"],
             "driver_name": res["driver_name"], "lng": res["lng"], "lat": res["lat"],
             "speed_kmh": res["speed_kmh"], "recorded_at": iso(res["recorded_at"])} for a in res["alerts"]]


# ------------------------------------------------------------------ đọc dữ liệu
def last_position(db: Session, driver_id: int) -> dict | None:
    row = db.execute(
        text("SELECT ST_X(last_location) AS lng, ST_Y(last_location) AS lat, last_seen "
             "FROM drivers WHERE user_id = :id"), {"id": driver_id}).mappings().first()
    if row is None or row["lng"] is None:
        return None
    return {"lng": row["lng"], "lat": row["lat"], "last_seen": iso(row["last_seen"])}


def fleet_live(db: Session, include_offline: bool = False) -> dict:
    """GeoJSON FeatureCollection: vị trí, vận tốc, trạng thái của các tài xế."""
    offline_sql = "" if include_offline else "AND d.work_status <> 'OFFLINE'"
    rows = db.execute(text(f"""
        SELECT d.user_id AS driver_id, u.full_name, v.plate_number, d.work_status, d.last_seen,
               ST_X(d.last_location) AS lng, ST_Y(d.last_location) AS lat,
               g.speed_kmh, g.heading, o.id AS order_id
        FROM drivers d
        JOIN users u ON u.id = d.user_id
        LEFT JOIN vehicles v ON v.id = d.vehicle_id
        LEFT JOIN LATERAL (SELECT speed_kmh, heading FROM gps_logs
                           WHERE driver_id = d.user_id ORDER BY recorded_at DESC LIMIT 1) g ON TRUE
        LEFT JOIN LATERAL (SELECT id FROM orders
                           WHERE driver_id = d.user_id
                             AND status IN ('ASSIGNED', 'ACCEPTED', 'PICKED_UP', 'DELIVERING') LIMIT 1) o ON TRUE
        WHERE d.last_location IS NOT NULL {offline_sql}
        ORDER BY d.user_id
    """)).mappings().all()
    features = []
    for r in rows:
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [r["lng"], r["lat"]]},
            "properties": {
                "driver_id": r["driver_id"], "full_name": r["full_name"], "plate_number": r["plate_number"],
                "work_status": r["work_status"], "last_seen": iso(r["last_seen"]),
                "speed_kmh": float(r["speed_kmh"]) if r["speed_kmh"] is not None else None,
                "heading": float(r["heading"]) if r["heading"] is not None else None,
                "order_id": r["order_id"],
            },
        })
    return {"type": "FeatureCollection", "generated_at": iso(datetime.now(timezone.utc)), "features": features}


def trips(db: Session, driver_id: int, ts_from: datetime | None, ts_to: datetime | None,
          order_id: int | None = None) -> dict:
    """Hành trình của một tài xế trong khoảng thời gian (mặc định 24 giờ gần nhất)."""
    if db.get(Driver, driver_id) is None:
        raise HTTPException(404, "Không tìm thấy tài xế")
    ts_to = ts_to or datetime.now(timezone.utc)
    ts_from = ts_from or (ts_to - timedelta(hours=24))
    if ts_from > ts_to:
        raise HTTPException(400, "Thời điểm bắt đầu (from) phải trước thời điểm kết thúc (to)")
    q = (select(GpsLog.recorded_at, GpsLog.speed_kmh, func.ST_X(GpsLog.location), func.ST_Y(GpsLog.location))
         .where(GpsLog.driver_id == driver_id, GpsLog.recorded_at >= ts_from, GpsLog.recorded_at <= ts_to)
         .order_by(GpsLog.recorded_at).limit(50000))
    if order_id is not None:
        q = q.where(GpsLog.order_id == order_id)
    rows = [(r[0], float(r[1]) if r[1] is not None else None, float(r[2]), float(r[3])) for r in db.execute(q).all()]
    result = compute_trip(rows, settings.stop_speed_kmh, settings.stop_min_seconds)
    result.update({"driver_id": driver_id, "time_from": ts_from, "time_to": ts_to})
    return result


# ------------------------------------------------------------------ cảnh báo
def list_alerts(db: Session, skip: int, limit: int, alert_type: str | None, resolved: bool | None,
                driver_id: int | None, ts_from: datetime | None, ts_to: datetime | None):
    q = select(Alert).order_by(Alert.id.desc())
    if alert_type:
        q = q.where(Alert.alert_type == alert_type)
    if resolved is not None:
        q = q.where(Alert.is_resolved.is_(resolved))
    if driver_id is not None:
        q = q.where(Alert.driver_id == driver_id)
    if ts_from is not None:
        q = q.where(Alert.created_at >= ts_from)
    if ts_to is not None:
        q = q.where(Alert.created_at <= ts_to)
    return db.scalars(q.offset(skip).limit(limit)).all()


def resolve_alert(db: Session, alert_id: int) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Không tìm thấy cảnh báo")
    if alert.is_resolved:
        raise HTTPException(409, "Cảnh báo đã được xử lý trước đó")
    alert.is_resolved = True
    db.commit()
    db.refresh(alert)
    return alert
"""Quản lý kết nối WebSocket trong bộ nhớ (một tiến trình).

- admins: các màn hình giám sát đội xe (/ws/admin/fleet)
- order_watchers: các kết nối theo dõi một đơn (/ws/orders/{id})
Muốn chạy nhiều tiến trình phải thay bằng Redis pub/sub (xem phần Hướng phát triển).
"""
from collections import defaultdict

from starlette.websockets import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self.admins: set[WebSocket] = set()
        self.order_watchers: dict[int, set[WebSocket]] = defaultdict(set)

    def add_admin(self, ws: WebSocket) -> None:
        self.admins.add(ws)

    def watch_order(self, order_id: int, ws: WebSocket) -> None:
        self.order_watchers[order_id].add(ws)

    def remove(self, ws: WebSocket) -> None:
        self.admins.discard(ws)
        for order_id in list(self.order_watchers):
            self.order_watchers[order_id].discard(ws)
            if not self.order_watchers[order_id]:
                del self.order_watchers[order_id]

    async def _send_many(self, sockets, data: dict) -> None:
        dead = []
        for ws in list(sockets):
            try:
                await ws.send_json(data)
            except Exception:                     # kết nối đã đóng hoặc lỗi gửi: bỏ khỏi danh sách
                dead.append(ws)
        for ws in dead:
            self.remove(ws)

    async def publish_location(self, payload: dict) -> None:
        await self._send_many(self.admins, payload)
        order_id = payload.get("order_id")
        if order_id is not None:
            await self._send_many(self.order_watchers.get(order_id, set()), payload)

    async def publish_alert(self, payload: dict) -> None:
        await self._send_many(self.admins, payload)

    def stats(self) -> dict:
        return {"admins": len(self.admins), "orders_watched": len(self.order_watchers)}


manager = ConnectionManager()
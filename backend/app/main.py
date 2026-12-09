from fastapi import FastAPI

from app.routers import auth, drivers, fare_configs, monitoring, orders, users, vehicles, ws

app = FastAPI(
    title="GPS Fleet Tracking API",
    version="0.4.0",
    description="Backend giao hàng tích hợp giám sát đội xe GPS (Tuần 8: GPS thời gian thực, cảnh báo, WebSocket)",
)

for r in (auth.router, users.router, vehicles.router, drivers.router, orders.router,
          fare_configs.router, monitoring.router):
    app.include_router(r, prefix="/api/v1")

app.include_router(ws.router)        # WebSocket: /ws/driver, /ws/orders/{id}, /ws/admin/fleet (không có /api/v1)


@app.get("/", tags=["Health"])
def health():
    return {"status": "ok"}
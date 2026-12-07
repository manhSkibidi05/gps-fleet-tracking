from fastapi import FastAPI

from app.routers import auth, drivers, fare_configs, orders, users, vehicles

app = FastAPI(
    title="GPS Fleet Tracking API",
    version="0.2.0",
    description="Backend giao hàng tích hợp giám sát đội xe GPS (Tuần 6: hoàn thiện 22 end-point CRUD)",
)

for r in (auth.router, users.router, vehicles.router, drivers.router, orders.router, fare_configs.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/", tags=["Health"])
def health():
    return {"status": "ok"}
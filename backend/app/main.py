from fastapi import FastAPI

from app.routers import auth, drivers, users, vehicles

app = FastAPI(
    title="GPS Fleet Tracking API",
    version="0.1.0",
    description="Backend giao hàng tích hợp giám sát đội xe GPS",
)

for r in (auth.router, users.router, vehicles.router, drivers.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/", tags=["Health"])
def health():
    return {"status": "ok"}
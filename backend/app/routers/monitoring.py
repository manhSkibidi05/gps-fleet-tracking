from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import get_db
from app.core.deps import require_role
from app.models import User
from app.schemas import AlertOut, AlertType, GpsIn, GpsResult, TripOut
from app.services import gps_service
from app.services.ws_manager import manager

router = APIRouter(tags=["GPS và giám sát"])
admin_only = require_role("ADMIN")
driver_only = require_role("DRIVER")


@router.post("/gps/locations", response_model=GpsResult)
async def post_location(data: GpsIn, current: User = Depends(driver_only)):
    """Phương án dự phòng: gửi một điểm GPS qua HTTP (kênh chính là WebSocket /ws/driver)."""
    res = await run_in_threadpool(gps_service.process_gps_new_session, current.id, data)
    await manager.publish_location(gps_service.location_payload(res))
    for payload in gps_service.alert_payloads(res):
        await manager.publish_alert(payload)
    return res


@router.get("/fleet/live")
def fleet_live(include_offline: bool = False, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return gps_service.fleet_live(db, include_offline)


@router.get("/drivers/{driver_id}/trips", response_model=TripOut)
def driver_trips(
    driver_id: int,
    time_from: datetime | None = Query(None, alias="from"),
    time_to: datetime | None = Query(None, alias="to"),
    order_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    return gps_service.trips(db, driver_id, time_from, time_to, order_id)


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    alert_type: AlertType | None = Query(None, alias="type"),
    resolved: bool | None = None,
    driver_id: int | None = None,
    time_from: datetime | None = Query(None, alias="from"),
    time_to: datetime | None = Query(None, alias="to"),
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    return gps_service.list_alerts(db, skip, limit, alert_type, resolved, driver_id, time_from, time_to)


@router.patch("/alerts/{alert_id}/resolve", response_model=AlertOut)
def resolve_alert(alert_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return gps_service.resolve_alert(db, alert_id)
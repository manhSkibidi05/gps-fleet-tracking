from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas import (DriverCreate, DriverOut, DriverStatusIn, DriverUpdate, NearbyDriverOut, WorkStatus)
from app.services import driver_service

router = APIRouter(prefix="/drivers", tags=["Drivers"])
admin_only = require_role("ADMIN")
driver_or_admin = require_role("DRIVER", "ADMIN")


@router.post("", response_model=DriverOut, status_code=201)
def create_driver(data: DriverCreate, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return driver_service.create(db, data)


@router.get("", response_model=list[DriverOut])
def list_drivers(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    work_status: WorkStatus | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    return driver_service.list_all(db, skip, limit, work_status)


# LƯU Ý: "/nearby" phải khai báo TRƯỚC "/{driver_id}", nếu không FastAPI coi "nearby" là một mã tài xế.
@router.get("/nearby", response_model=list[NearbyDriverOut])
def nearby_drivers(
    lng: float = Query(ge=-180, le=180),
    lat: float = Query(ge=-90, le=90),
    radius_m: int = Query(3000, ge=1, le=20000),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    return driver_service.nearby(db, lng, lat, radius_m, limit)


@router.get("/{driver_id}", response_model=DriverOut)
def get_driver(driver_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    if current.role != "ADMIN" and current.id != driver_id:
        raise HTTPException(403, "Không đủ quyền truy cập")
    return driver_service.get(db, driver_id)


@router.put("/{driver_id}", response_model=DriverOut)
def update_driver(driver_id: int, data: DriverUpdate, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return driver_service.update(db, driver_id, data)


@router.delete("/{driver_id}", status_code=204)
def delete_driver(driver_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    driver_service.delete(db, driver_id)


@router.patch("/{driver_id}/status", response_model=DriverOut)
def set_driver_status(driver_id: int, data: DriverStatusIn, db: Session = Depends(get_db),
                      current: User = Depends(driver_or_admin)):
    if current.role == "DRIVER" and current.id != driver_id:
        raise HTTPException(403, "Chỉ được đổi trạng thái của chính mình")
    return driver_service.set_status(db, driver_id, data.work_status)
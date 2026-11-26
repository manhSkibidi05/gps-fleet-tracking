from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas import DriverCreate, DriverOut, DriverUpdate, WorkStatus
from app.services import driver_service

router = APIRouter(prefix="/drivers", tags=["Drivers"])
admin_only = require_role("ADMIN")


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
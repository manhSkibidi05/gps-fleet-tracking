from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_role
from app.models import User
from app.schemas import VehicleCreate, VehicleOut, VehicleStatus, VehicleUpdate
from app.services import vehicle_service

router = APIRouter(prefix="/vehicles", tags=["Vehicles"])
admin_only = require_role("ADMIN")
admin_or_driver = require_role("ADMIN", "DRIVER")


@router.post("", response_model=VehicleOut, status_code=201)
def create_vehicle(data: VehicleCreate, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return vehicle_service.create(db, data)


@router.get("", response_model=list[VehicleOut])
def list_vehicles(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: VehicleStatus | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(admin_or_driver),
):
    return vehicle_service.list_all(db, skip, limit, status)


@router.get("/{vehicle_id}", response_model=VehicleOut)
def get_vehicle(vehicle_id: int, db: Session = Depends(get_db), _: User = Depends(admin_or_driver)):
    return vehicle_service.get(db, vehicle_id)


@router.put("/{vehicle_id}", response_model=VehicleOut)
def update_vehicle(vehicle_id: int, data: VehicleUpdate, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return vehicle_service.update(db, vehicle_id, data)


@router.delete("/{vehicle_id}", status_code=204)
def delete_vehicle(vehicle_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    vehicle_service.delete(db, vehicle_id)
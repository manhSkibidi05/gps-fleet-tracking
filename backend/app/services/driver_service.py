from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Driver, User, Vehicle


def _check_vehicle(db: Session, vehicle_id: int | None):
    if vehicle_id is not None and db.get(Vehicle, vehicle_id) is None:
        raise HTTPException(400, "Phương tiện không tồn tại")


def _commit(db: Session, msg: str):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, msg)


def create(db: Session, data) -> Driver:
    user = db.get(User, data.user_id)
    if not user:
        raise HTTPException(404, "Không tìm thấy người dùng")
    if user.role != "DRIVER":
        raise HTTPException(400, "Người dùng không có vai trò DRIVER")
    if db.get(Driver, data.user_id):
        raise HTTPException(409, "Hồ sơ tài xế đã tồn tại")
    _check_vehicle(db, data.vehicle_id)
    d = Driver(user_id=data.user_id, license_no=data.license_no, vehicle_id=data.vehicle_id)
    db.add(d)
    _commit(db, "Số giấy phép đã tồn tại")
    db.refresh(d)
    return d


def list_all(db: Session, skip: int, limit: int, work_status: str | None = None):
    q = select(Driver).order_by(Driver.user_id).offset(skip).limit(limit)
    if work_status:
        q = q.where(Driver.work_status == work_status)
    return db.scalars(q).all()


def get(db: Session, driver_id: int) -> Driver:
    d = db.get(Driver, driver_id)
    if not d:
        raise HTTPException(404, "Không tìm thấy tài xế")
    return d


def update(db: Session, driver_id: int, data) -> Driver:
    d = get(db, driver_id)
    _check_vehicle(db, data.vehicle_id)
    d.license_no = data.license_no
    d.vehicle_id = data.vehicle_id
    d.work_status = data.work_status
    _commit(db, "Số giấy phép đã tồn tại")
    db.refresh(d)
    return d


def delete(db: Session, driver_id: int) -> None:
    d = get(db, driver_id)
    try:
        db.delete(d)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Tài xế đã có đơn hàng liên quan, không thể xóa")
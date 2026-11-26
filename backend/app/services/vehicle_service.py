from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Vehicle


def _commit(db: Session):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Biển số xe đã tồn tại")


def create(db: Session, data) -> Vehicle:
    v = Vehicle(**data.model_dump())
    db.add(v)
    _commit(db)
    db.refresh(v)
    return v


def list_all(db: Session, skip: int, limit: int, status: str | None = None):
    q = select(Vehicle).order_by(Vehicle.id).offset(skip).limit(limit)
    if status:
        q = q.where(Vehicle.status == status)
    return db.scalars(q).all()


def get(db: Session, vehicle_id: int) -> Vehicle:
    v = db.get(Vehicle, vehicle_id)
    if not v:
        raise HTTPException(404, "Không tìm thấy phương tiện")
    return v


def update(db: Session, vehicle_id: int, data) -> Vehicle:
    v = get(db, vehicle_id)
    for k, val in data.model_dump().items():
        setattr(v, k, val)
    _commit(db)
    db.refresh(v)
    return v


def delete(db: Session, vehicle_id: int) -> None:
    v = get(db, vehicle_id)
    db.delete(v)
    db.commit()
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from app.models import FareConfig


def list_all(db: Session, active_only: bool = False):
    q = select(FareConfig).order_by(FareConfig.id)
    if active_only:
        q = q.where(FareConfig.is_active.is_(True))
    return db.scalars(q).all()


def get(db: Session, config_id: int) -> FareConfig:
    cfg = db.get(FareConfig, config_id)
    if cfg is None:
        raise HTTPException(404, "Không tìm thấy cấu hình cước")
    return cfg


def update(db: Session, config_id: int, data) -> FareConfig:
    cfg = get(db, config_id)
    if data.is_active:
        # chỉ một cấu hình được áp dụng tại một thời điểm
        db.execute(sa_update(FareConfig).where(FareConfig.id != config_id).values(is_active=False))
    elif cfg.is_active:
        others = db.scalar(select(func.count()).select_from(FareConfig)
                           .where(FareConfig.id != config_id, FareConfig.is_active.is_(True)))
        if not others:
            raise HTTPException(409, "Phải có ít nhất một cấu hình cước đang áp dụng")
    cfg.base_fee = data.base_fee
    cfg.base_km = data.base_km
    cfg.per_km_fee = data.per_km_fee
    cfg.is_active = data.is_active
    db.commit()
    db.refresh(cfg)
    return cfg
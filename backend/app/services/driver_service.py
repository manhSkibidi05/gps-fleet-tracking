from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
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


# ---------------------------------------------------------------- Tuần 7
def set_status(db: Session, driver_id: int, new_status: str) -> Driver:
    """Bật/tắt trạng thái làm việc. Không đổi được khi tài xế đang BUSY (đang có đơn)."""
    d = get(db, driver_id)
    if d.work_status == "BUSY":
        raise HTTPException(409, "Tài xế đang có đơn, không thể đổi trạng thái làm việc")
    d.work_status = new_status
    if new_status == "ONLINE":
        d.last_seen = func.now()
    db.commit()
    db.refresh(d)
    return d


def nearby(db: Session, lng: float, lat: float, radius_m: int = 3000, limit: int = 10) -> list[dict]:
    """Tài xế ONLINE, không có đơn đang xử lý, trong bán kính, sắp xếp từ gần đến xa."""
    stale_sql, params = "", {"lng": lng, "lat": lat, "r": radius_m, "deg": radius_m / 100000.0, "lim": limit}
    if settings.driver_stale_minutes > 0:
        stale_sql = "AND d.last_seen > NOW() - (:stale * INTERVAL '1 minute')"
        params["stale"] = settings.driver_stale_minutes
    sql = text(f"""
        WITH p AS (SELECT ST_SetSRID(ST_MakePoint(:lng, :lat), 4326) AS geom)
        SELECT d.user_id AS driver_id, u.full_name, v.plate_number, d.work_status, d.last_seen,
            ST_X(d.last_location) AS lng, ST_Y(d.last_location) AS lat,
            ROUND(ST_Distance(CAST(d.last_location AS geography), CAST(p.geom AS geography))) AS distance_m
        FROM drivers d
        JOIN users u ON u.id = d.user_id AND u.is_active
        LEFT JOIN vehicles v ON v.id = d.vehicle_id
        CROSS JOIN p
        WHERE d.work_status = 'ONLINE'
        AND d.last_location IS NOT NULL
        AND d.last_location && ST_Expand(p.geom, :deg)
        AND ST_DWithin(CAST(d.last_location AS geography), CAST(p.geom AS geography), :r)
        AND NOT EXISTS (SELECT 1 FROM orders o
                        WHERE o.driver_id = d.user_id
                            AND o.status IN ('ASSIGNED', 'ACCEPTED', 'PICKED_UP', 'DELIVERING'))
        {stale_sql}
        ORDER BY distance_m, d.user_id
        LIMIT :lim
    """)
    return [dict(r) for r in db.execute(sql, params).mappings().all()]
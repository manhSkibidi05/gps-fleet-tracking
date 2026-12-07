from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import Driver, FareConfig, Order, OrderStatusHistory, User

CANCELLABLE = ("PENDING", "ASSIGNED", "ACCEPTED")     # chưa lấy hàng thì còn hủy được
LABEL = {"pickup": "lấy hàng", "dropoff": "giao hàng"}


# ------------------------------------------------------------------ hàm hỗ trợ
def _point(lng: float, lat: float):
    return func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326)


def _check_in_boundary(db: Session, **points):
    """Mỗi điểm phải nằm trong ranh giới quận (ST_Within)."""
    if not db.scalar(text("SELECT COUNT(*) FROM district_boundary")):
        raise HTTPException(503, "Chưa có ranh giới quận trong CSDL (hãy chạy 02_boundary.sql)")
    for key, (lng, lat) in points.items():
        inside = db.scalar(
            text("SELECT COALESCE(bool_or(ST_Within(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326), geom)), false) "
                 "FROM district_boundary"),
            {"lng": lng, "lat": lat},
        )
        if not inside:
            raise HTTPException(400, f"Điểm {LABEL[key]} nằm ngoài phạm vi phục vụ (quận Bắc Từ Liêm)")


def _straight_km(db: Session, p1, p2) -> float:
    """Khoảng cách đường chim bay (km). TẠM THỜI: tuần 7 sẽ thay bằng khoảng cách đường đi từ OSRM."""
    meters = db.scalar(
        text("SELECT ST_Distance("
             "CAST(ST_SetSRID(ST_MakePoint(:lng1, :lat1), 4326) AS geography), "
             "CAST(ST_SetSRID(ST_MakePoint(:lng2, :lat2), 4326) AS geography))"),
        {"lng1": p1[0], "lat1": p1[1], "lng2": p2[0], "lat2": p2[1]},
    )
    return round(float(meters) / 1000, 2)


def _calc_fee(db: Session, km: float) -> float:
    """cước = phí cơ bản + max(0, km - số km cơ bản) x đơn giá mỗi km (cấu hình đang áp dụng)."""
    cfg = db.scalar(select(FareConfig).where(FareConfig.is_active.is_(True)).order_by(FareConfig.id.desc()))
    if cfg is None:
        raise HTTPException(400, "Chưa có cấu hình cước đang áp dụng")
    extra = max(0.0, km - float(cfg.base_km))
    return round(float(cfg.base_fee) + extra * float(cfg.per_km_fee))


def _prepare(db: Session, data):
    pickup = (data.pickup_lng, data.pickup_lat)
    dropoff = (data.dropoff_lng, data.dropoff_lat)
    _check_in_boundary(db, pickup=pickup, dropoff=dropoff)
    km = _straight_km(db, pickup, dropoff)
    if km <= 0:
        raise HTTPException(400, "Điểm lấy hàng và điểm giao hàng trùng nhau")
    return km, _calc_fee(db, km)


def _can_view(order: Order, user: User) -> bool:
    if user.role == "ADMIN":
        return True
    if user.role == "CUSTOMER":
        return order.customer_id == user.id
    if user.role == "DRIVER":
        return order.driver_id == user.id
    return False


def _history(db: Session, order_id: int, status: str, user_id: int):
    db.add(OrderStatusHistory(order_id=order_id, status=status, changed_by=user_id))


# ------------------------------------------------------------------ CRUD
def create(db: Session, data, current: User) -> Order:
    if current.role == "ADMIN":
        if data.customer_id is None:
            raise HTTPException(400, "Admin cần chỉ định customer_id")
        customer = db.get(User, data.customer_id)
        if customer is None or customer.role != "CUSTOMER":
            raise HTTPException(400, "customer_id không hợp lệ (phải là tài khoản khách hàng)")
        customer_id = customer.id
    else:
        customer_id = current.id

    km, fee = _prepare(db, data)
    order = Order(
        customer_id=customer_id,
        pickup_address=data.pickup_address,
        dropoff_address=data.dropoff_address,
        pickup_point=_point(data.pickup_lng, data.pickup_lat),
        dropoff_point=_point(data.dropoff_lng, data.dropoff_lat),
        distance_km=km,
        fee=fee,
        status="PENDING",
    )
    db.add(order)
    db.flush()                                   # có order.id để ghi lịch sử
    _history(db, order.id, "PENDING", current.id)
    db.commit()
    db.refresh(order)
    return order


def list_all(db: Session, current: User, skip: int, limit: int,
             status: str | None = None, customer_id: int | None = None, driver_id: int | None = None):
    q = select(Order).order_by(Order.id.desc())
    if current.role == "CUSTOMER":
        q = q.where(Order.customer_id == current.id)
    elif current.role == "DRIVER":
        q = q.where(Order.driver_id == current.id)
    else:                                         # ADMIN: được lọc thêm
        if customer_id is not None:
            q = q.where(Order.customer_id == customer_id)
        if driver_id is not None:
            q = q.where(Order.driver_id == driver_id)
    if status:
        q = q.where(Order.status == status)
    return db.scalars(q.offset(skip).limit(limit)).all()


def get(db: Session, order_id: int, current: User) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(404, "Không tìm thấy đơn hàng")
    if not _can_view(order, current):
        raise HTTPException(403, "Không đủ quyền truy cập")
    return order


def update(db: Session, order_id: int, data, current: User) -> Order:
    order = get(db, order_id, current)
    if order.status != "PENDING":
        raise HTTPException(409, "Chỉ sửa được đơn đang chờ gán (PENDING)")
    km, fee = _prepare(db, data)
    order.pickup_address = data.pickup_address
    order.dropoff_address = data.dropoff_address
    order.pickup_point = _point(data.pickup_lng, data.pickup_lat)
    order.dropoff_point = _point(data.dropoff_lng, data.dropoff_lat)
    order.distance_km = km
    order.fee = fee
    order.updated_at = func.now()
    db.commit()
    db.refresh(order)
    return order


def cancel(db: Session, order_id: int, current: User) -> None:
    """DELETE = hủy mềm: đổi trạng thái sang CANCELLED, vẫn giữ bản ghi để đối soát."""
    order = get(db, order_id, current)
    if order.status not in CANCELLABLE:
        raise HTTPException(409, f"Không thể hủy đơn ở trạng thái {order.status}")
    order.status = "CANCELLED"
    order.updated_at = func.now()
    if order.driver_id is not None:               # trả tài xế về trạng thái rảnh
        driver = db.get(Driver, order.driver_id)
        if driver is not None and driver.work_status == "BUSY":
            driver.work_status = "ONLINE"
    _history(db, order.id, "CANCELLED", current.id)
    db.commit()
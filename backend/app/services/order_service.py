from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Driver, FareConfig, Order, OrderStatusHistory, User
from app.services import driver_service, routing_service

CANCELLABLE = ("PENDING", "ASSIGNED", "ACCEPTED")                    # chưa lấy hàng thì còn hủy được
ACTIVE = ("ASSIGNED", "ACCEPTED", "PICKED_UP", "DELIVERING")          # đơn đang được xử lý
TRANSITIONS = {                                                       # luồng trạng thái do tài xế thực hiện
    "ASSIGNED": "ACCEPTED",
    "ACCEPTED": "PICKED_UP",
    "PICKED_UP": "DELIVERING",
    "DELIVERING": "COMPLETED",
}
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


def _calc_fee(db: Session, km: float) -> float:
    """cước = phí cơ bản + max(0, km - số km cơ bản) x đơn giá mỗi km (cấu hình đang áp dụng)."""
    cfg = db.scalar(select(FareConfig).where(FareConfig.is_active.is_(True)).order_by(FareConfig.id.desc()))
    if cfg is None:
        raise HTTPException(400, "Chưa có cấu hình cước đang áp dụng")
    extra = max(0.0, km - float(cfg.base_km))
    return round(float(cfg.base_fee) + extra * float(cfg.per_km_fee))


def _prepare(db: Session, data):
    """Kiểm tra ranh giới, lấy khoảng cách (OSRM hoặc dự phòng) và tính cước."""
    pickup = (data.pickup_lng, data.pickup_lat)
    dropoff = (data.dropoff_lng, data.dropoff_lat)
    _check_in_boundary(db, pickup=pickup, dropoff=dropoff)
    info = routing_service.get_route(pickup, dropoff)
    if info.distance_km <= 0:
        raise HTTPException(400, "Điểm lấy hàng và điểm giao hàng trùng nhau")
    return info, _calc_fee(db, info.distance_km)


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


def _get_locked(db: Session, order_id: int) -> Order:
    """Đọc đơn và khóa dòng (SELECT ... FOR UPDATE) để hai thao tác không ghi đè nhau."""
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update()
                      .execution_options(populate_existing=True))   # đọc lại giá trị mới nhất sau khi khóa
    if order is None:
        raise HTTPException(404, "Không tìm thấy đơn hàng")
    return order


def _release_driver(db: Session, driver_id: int | None):
    """Trả tài xế về trạng thái rảnh (ONLINE) nếu đang BUSY."""
    if driver_id is None:
        return
    driver = db.get(Driver, driver_id)
    if driver is not None and driver.work_status == "BUSY":
        driver.work_status = "ONLINE"


# ------------------------------------------------------------------ CRUD (Tuần 6)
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

    info, fee = _prepare(db, data)
    order = Order(
        customer_id=customer_id,
        pickup_address=data.pickup_address,
        dropoff_address=data.dropoff_address,
        pickup_point=_point(data.pickup_lng, data.pickup_lat),
        dropoff_point=_point(data.dropoff_lng, data.dropoff_lat),
        distance_km=info.distance_km,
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
    info, fee = _prepare(db, data)
    order.pickup_address = data.pickup_address
    order.dropoff_address = data.dropoff_address
    order.pickup_point = _point(data.pickup_lng, data.pickup_lat)
    order.dropoff_point = _point(data.dropoff_lng, data.dropoff_lat)
    order.distance_km = info.distance_km
    order.fee = fee
    order.updated_at = func.now()
    db.commit()
    db.refresh(order)
    return order


def cancel(db: Session, order_id: int, current: User) -> None:
    """DELETE = hủy mềm: đổi trạng thái sang CANCELLED, vẫn giữ bản ghi để đối soát."""
    get(db, order_id, current)                    # kiểm tra quyền và tồn tại
    order = _get_locked(db, order_id)
    if order.status not in CANCELLABLE:
        raise HTTPException(409, f"Không thể hủy đơn ở trạng thái {order.status}")
    order.status = "CANCELLED"
    order.updated_at = func.now()
    _release_driver(db, order.driver_id)
    _history(db, order.id, "CANCELLED", current.id)
    db.commit()


# ------------------------------------------------------------------ Tuần 7: nghiệp vụ
def estimate(db: Session, data) -> dict:
    """Báo giá: kiểm tra ranh giới, lấy khoảng cách, tính cước. Không ghi gì vào CSDL."""
    info, fee = _prepare(db, data)
    return {"distance_km": info.distance_km, "duration_min": info.duration_min, "fee": fee, "source": info.source}


def _assign(db: Session, order: Order, driver_id: int, admin: User) -> Order:
    """Gán đơn cho tài xế. Gọi khi đã khóa dòng đơn; ở đây khóa thêm dòng tài xế."""
    driver = db.scalar(select(Driver).where(Driver.user_id == driver_id).with_for_update())
    if driver is None:
        raise HTTPException(404, "Không tìm thấy tài xế")
    user = db.get(User, driver_id)
    if user is None or not user.is_active:
        raise HTTPException(409, "Tài khoản tài xế không hoạt động")
    if driver.work_status != "ONLINE":
        raise HTTPException(409, f"Tài xế không sẵn sàng (trạng thái {driver.work_status})")
    busy = db.scalar(select(func.count()).select_from(Order)
                     .where(Order.driver_id == driver_id, Order.status.in_(ACTIVE)))
    if busy:
        raise HTTPException(409, "Tài xế đang có đơn chưa hoàn thành")

    order.driver_id = driver_id
    order.status = "ASSIGNED"
    order.assigned_at = func.now()
    order.updated_at = func.now()
    driver.work_status = "BUSY"
    _history(db, order.id, "ASSIGNED", admin.id)
    try:
        db.commit()
    except IntegrityError:                        # chỉ mục duy nhất: tài xế đã có đơn đang xử lý
        db.rollback()
        raise HTTPException(409, "Tài xế đã có đơn đang xử lý")
    db.refresh(order)
    return order


def assign(db: Session, order_id: int, driver_id: int, admin: User) -> Order:
    order = _get_locked(db, order_id)
    if order.status != "PENDING":
        raise HTTPException(409, f"Chỉ gán được đơn đang chờ (PENDING), đơn này đang ở trạng thái {order.status}")
    return _assign(db, order, driver_id, admin)


def auto_assign(db: Session, order_id: int, radius_m: int, admin: User) -> Order:
    """Tự chọn tài xế khả dụng gần điểm lấy hàng nhất rồi gán đơn."""
    order = _get_locked(db, order_id)
    if order.status != "PENDING":
        raise HTTPException(409, f"Chỉ gán được đơn đang chờ (PENDING), đơn này đang ở trạng thái {order.status}")
    candidates = driver_service.nearby(db, order.pickup_lng, order.pickup_lat, radius_m, limit=5)
    for c in candidates:
        try:
            return _assign(db, order, c["driver_id"], admin)
        except HTTPException as e:
            if e.status_code != 409:              # lỗi khác 409 thì dừng; 409 = người khác vừa chiếm tài xế, thử người kế
                raise
    raise HTTPException(404, "Không có tài xế khả dụng trong bán kính tìm kiếm")


def change_status(db: Session, order_id: int, new_status: str, current: User) -> Order:
    """Tài xế phụ trách chuyển trạng thái đơn theo đúng thứ tự."""
    order = _get_locked(db, order_id)
    if order.driver_id != current.id:
        raise HTTPException(403, "Chỉ tài xế phụ trách đơn mới được đổi trạng thái")
    if TRANSITIONS.get(order.status) != new_status:
        raise HTTPException(409, f"Không thể chuyển từ {order.status} sang {new_status}")
    order.status = new_status
    order.updated_at = func.now()
    if new_status == "ACCEPTED":
        order.accepted_at = func.now()
    if new_status == "COMPLETED":
        _release_driver(db, order.driver_id)
    _history(db, order.id, new_status, current.id)
    db.commit()
    db.refresh(order)
    return order


def reject(db: Session, order_id: int, current: User) -> Order:
    """Tài xế từ chối đơn vừa được gán: đơn quay về PENDING để gán lại."""
    order = _get_locked(db, order_id)
    if order.driver_id != current.id:
        raise HTTPException(403, "Chỉ tài xế được gán đơn mới được từ chối")
    if order.status != "ASSIGNED":
        raise HTTPException(409, "Chỉ từ chối được đơn vừa được gán (ASSIGNED)")
    _release_driver(db, order.driver_id)
    order.driver_id = None
    order.status = "PENDING"
    order.assigned_at = None
    order.accepted_at = None
    order.updated_at = func.now()
    _history(db, order.id, "PENDING", current.id)
    db.commit()
    db.refresh(order)
    return order


def route(db: Session, order_id: int, current: User) -> dict:
    """Lộ trình từ điểm lấy đến điểm giao (GeoJSON LineString)."""
    order = get(db, order_id, current)
    info = routing_service.get_route((order.pickup_lng, order.pickup_lat),
                                     (order.dropoff_lng, order.dropoff_lat), with_geometry=True)
    return {"order_id": order.id, "source": info.source, "distance_km": info.distance_km,
            "duration_min": info.duration_min, "geometry": info.geometry}


def tracking(db: Session, order_id: int, current: User) -> dict:
    """Trạng thái đơn, thông tin và vị trí tài xế, thời gian đến dự kiến."""
    order = get(db, order_id, current)
    driver_info, eta = None, None
    if order.driver_id is not None:
        row = db.execute(
            text("SELECT u.full_name, v.plate_number, d.work_status, d.last_seen, "
                 "ST_X(d.last_location) AS lng, ST_Y(d.last_location) AS lat "
                 "FROM drivers d JOIN users u ON u.id = d.user_id "
                 "LEFT JOIN vehicles v ON v.id = d.vehicle_id WHERE d.user_id = :id"),
            {"id": order.driver_id},
        ).mappings().first()
        if row is not None:
            driver_info = dict(row)
            if row["lng"] is not None and order.status in ACTIVE:
                to_pickup = order.status in ("ASSIGNED", "ACCEPTED")
                target = (order.pickup_lng, order.pickup_lat) if to_pickup else (order.dropoff_lng, order.dropoff_lat)
                info = routing_service.get_route((row["lng"], row["lat"]), target)
                eta = {"target": "pickup" if to_pickup else "dropoff", "distance_km": info.distance_km,
                       "minutes": info.duration_min, "source": info.source}
    return {"order_id": order.id, "status": order.status, "driver": driver_info, "eta": eta}
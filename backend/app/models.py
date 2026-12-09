from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(15), unique=True)
    email: Mapped[str | None] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    plate_number: Mapped[str] = mapped_column(String(15), unique=True)
    vehicle_type: Mapped[str] = mapped_column(String(20), default="MOTORBIKE")
    capacity_kg: Mapped[float | None] = mapped_column(Numeric(6, 1, asdecimal=False))
    status: Mapped[str] = mapped_column(String(12), default="ACTIVE")


class Driver(Base):
    __tablename__ = "drivers"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    license_no: Mapped[str] = mapped_column(String(20), unique=True)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id", ondelete="SET NULL"))
    work_status: Mapped[str] = mapped_column(String(10), default="OFFLINE")
    last_location = mapped_column(Geometry("POINT", srid=4326), nullable=True)  # dùng ở các tuần GPS
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- Tuần 6
class FareConfig(Base):
    __tablename__ = "fare_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    base_fee: Mapped[float] = mapped_column(Numeric(10, 0, asdecimal=False))
    base_km: Mapped[float] = mapped_column(Numeric(4, 1, asdecimal=False))
    per_km_fee: Mapped[float] = mapped_column(Numeric(10, 0, asdecimal=False))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.user_id"))
    pickup_address: Mapped[str | None] = mapped_column(String(255))
    dropoff_address: Mapped[str | None] = mapped_column(String(255))
    pickup_point = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    dropoff_point = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    distance_km: Mapped[float | None] = mapped_column(Numeric(6, 2, asdecimal=False))
    fee: Mapped[float | None] = mapped_column(Numeric(12, 0, asdecimal=False))
    status: Mapped[str] = mapped_column(String(12), default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # Tuần 7: lúc Admin gán đơn
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # Tuần 7: lúc tài xế nhận đơn

    # Tọa độ đọc ra dạng số (kinh độ, vĩ độ) để trả về cho người dùng
    pickup_lng = column_property(func.ST_X(pickup_point))
    pickup_lat = column_property(func.ST_Y(pickup_point))
    dropoff_lng = column_property(func.ST_X(dropoff_point))
    dropoff_lat = column_property(func.ST_Y(dropoff_point))


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(12))
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- Tuần 8
class GpsLog(Base):
    __tablename__ = "gps_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.user_id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    location = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    speed_kmh: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    heading: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    # cột này không có giá trị mặc định ở CSDL nên đặt mặc định phía ứng dụng
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.user_id"))
    alert_type: Mapped[str] = mapped_column(String(20))
    location = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    speed_kmh: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    lng = column_property(func.ST_X(location))
    lat = column_property(func.ST_Y(location))
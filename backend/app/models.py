from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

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
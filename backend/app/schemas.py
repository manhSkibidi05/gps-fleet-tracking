from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["CUSTOMER", "DRIVER", "ADMIN"]
VehicleStatus = Literal["ACTIVE", "MAINTENANCE", "INACTIVE"]
WorkStatus = Literal["OFFLINE", "ONLINE", "BUSY"]
PHONE_PATTERN = r"^0\d{9}$"


class PasswordMixin(BaseModel):
    password: str = Field(min_length=6)

    @field_validator("password")
    @classmethod
    def check_bytes(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:   # giới hạn của bcrypt
            raise ValueError("Mật khẩu tối đa 72 byte")
        return v


# ---------- Auth / Users ----------
class RegisterIn(PasswordMixin):
    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(pattern=PHONE_PATTERN)
    email: str | None = Field(default=None, max_length=100)
    role: Literal["CUSTOMER", "DRIVER"] = "CUSTOMER"   # không cho tự đăng ký ADMIN


class LoginIn(BaseModel):
    phone: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class UserCreate(PasswordMixin):
    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(pattern=PHONE_PATTERN)
    email: str | None = Field(default=None, max_length=100)
    role: Role = "CUSTOMER"


class UserUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(pattern=PHONE_PATTERN)
    email: str | None = Field(default=None, max_length=100)
    role: Role
    is_active: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    phone: str
    email: str | None
    role: str
    is_active: bool
    created_at: datetime


# ---------- Vehicles ----------
class VehicleCreate(BaseModel):
    plate_number: str = Field(min_length=5, max_length=15)
    vehicle_type: str = Field(default="MOTORBIKE", max_length=20)
    capacity_kg: float | None = Field(default=None, ge=0)
    status: VehicleStatus = "ACTIVE"


class VehicleUpdate(BaseModel):
    plate_number: str = Field(min_length=5, max_length=15)
    vehicle_type: str = Field(max_length=20)
    capacity_kg: float | None = Field(default=None, ge=0)
    status: VehicleStatus


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    plate_number: str
    vehicle_type: str
    capacity_kg: float | None
    status: str


# ---------- Drivers ----------
class DriverCreate(BaseModel):
    user_id: int
    license_no: str = Field(min_length=5, max_length=20)
    vehicle_id: int | None = None


class DriverUpdate(BaseModel):
    license_no: str = Field(min_length=5, max_length=20)
    vehicle_id: int | None = None
    work_status: WorkStatus


class DriverOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: int
    license_no: str
    vehicle_id: int | None
    work_status: str
    last_seen: datetime | None


# ---------------------------------------------------------------- Tuần 6
OrderStatus = Literal["PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP", "DELIVERING", "COMPLETED", "CANCELLED"]


class OrderCreate(BaseModel):
    pickup_address: str | None = Field(default=None, max_length=255)
    dropoff_address: str | None = Field(default=None, max_length=255)
    pickup_lng: float = Field(ge=-180, le=180)
    pickup_lat: float = Field(ge=-90, le=90)
    dropoff_lng: float = Field(ge=-180, le=180)
    dropoff_lat: float = Field(ge=-90, le=90)
    customer_id: int | None = None      # chỉ Admin dùng để tạo đơn thay khách hàng


class OrderUpdate(BaseModel):
    pickup_address: str | None = Field(default=None, max_length=255)
    dropoff_address: str | None = Field(default=None, max_length=255)
    pickup_lng: float = Field(ge=-180, le=180)
    pickup_lat: float = Field(ge=-90, le=90)
    dropoff_lng: float = Field(ge=-180, le=180)
    dropoff_lat: float = Field(ge=-90, le=90)


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer_id: int
    driver_id: int | None
    pickup_address: str | None
    dropoff_address: str | None
    pickup_lng: float
    pickup_lat: float
    dropoff_lng: float
    dropoff_lat: float
    distance_km: float | None
    fee: float | None
    status: str
    created_at: datetime
    updated_at: datetime
    assigned_at: datetime | None = None
    accepted_at: datetime | None = None


class FareConfigUpdate(BaseModel):
    base_fee: float = Field(ge=0)
    base_km: float = Field(ge=0, le=999)
    per_km_fee: float = Field(ge=0)
    is_active: bool


class FareConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    base_fee: float
    base_km: float
    per_km_fee: float
    is_active: bool


# ---------------------------------------------------------------- Tuần 7
class EstimateIn(BaseModel):
    pickup_lng: float = Field(ge=-180, le=180)
    pickup_lat: float = Field(ge=-90, le=90)
    dropoff_lng: float = Field(ge=-180, le=180)
    dropoff_lat: float = Field(ge=-90, le=90)


class EstimateOut(BaseModel):
    distance_km: float
    duration_min: float
    fee: float
    source: str                     # "osrm" hoặc "fallback"


class AssignIn(BaseModel):
    driver_id: int


class OrderStatusIn(BaseModel):
    status: Literal["ACCEPTED", "PICKED_UP", "DELIVERING", "COMPLETED"]


class DriverStatusIn(BaseModel):
    work_status: Literal["ONLINE", "OFFLINE"]       # BUSY do hệ thống tự đặt khi gán đơn


class NearbyDriverOut(BaseModel):
    driver_id: int
    full_name: str
    plate_number: str | None
    work_status: str
    last_seen: datetime | None
    lng: float
    lat: float
    distance_m: float


class RouteOut(BaseModel):
    order_id: int
    source: str
    distance_km: float
    duration_min: float
    geometry: dict | None


class DriverTrack(BaseModel):
    full_name: str
    plate_number: str | None
    work_status: str
    last_seen: datetime | None
    lng: float | None
    lat: float | None


class Eta(BaseModel):
    target: str                      # "pickup" hoặc "dropoff"
    distance_km: float
    minutes: float
    source: str


class TrackingOut(BaseModel):
    order_id: int
    status: str
    driver: DriverTrack | None
    eta: Eta | None


# ---------------------------------------------------------------- Tuần 8
AlertType = Literal["OVERSPEED", "OUT_OF_BOUNDARY"]


class GpsIn(BaseModel):
    lng: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)
    speed_kmh: float = Field(default=0, ge=0, le=200)
    heading: float = Field(default=0, ge=0, le=360)
    sent_at: int | None = None          # mili giây (epoch) lúc tài xế gửi; dùng để đo độ trễ


class AlertBrief(BaseModel):
    id: int
    alert_type: str


class GpsResult(BaseModel):
    id: int
    order_id: int | None
    recorded_at: datetime
    alerts: list[AlertBrief]


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    driver_id: int
    alert_type: str
    lng: float | None
    lat: float | None
    speed_kmh: float | None
    is_resolved: bool
    created_at: datetime


class StopOut(BaseModel):
    start: datetime
    end: datetime
    duration_s: int
    lng: float
    lat: float


class TripOut(BaseModel):
    driver_id: int
    time_from: datetime
    time_to: datetime
    num_points: int
    distance_km: float
    max_speed_kmh: float | None
    avg_speed_kmh: float | None
    stops: list[StopOut]
    geometry: dict | None
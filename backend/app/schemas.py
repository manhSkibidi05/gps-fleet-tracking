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
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User

PHONE, PASSWORD = "0345446102", "admin@123"

with SessionLocal() as db:
    u = db.scalar(select(User).where(User.phone == PHONE))
    if u:
        u.password_hash = hash_password(PASSWORD)
        u.role, u.is_active = "ADMIN", True
        print("Đã đặt lại mật khẩu admin")
    else:
        db.add(User(full_name="Quản trị viên", phone=PHONE, email="manhphanvp112@gmail.com",
                    password_hash=hash_password(PASSWORD), role="ADMIN"))
        print("Đã tạo admin")
    db.commit()
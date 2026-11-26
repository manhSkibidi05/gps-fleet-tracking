from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import User


def get_by_phone(db: Session, phone: str) -> User | None:
    return db.scalar(select(User).where(User.phone == phone))


def _check_duplicate(db: Session, phone: str, email: str | None, exclude_id: int | None = None):
    u = get_by_phone(db, phone)
    if u and u.id != exclude_id:
        raise HTTPException(409, "Số điện thoại đã tồn tại")
    if email:
        u = db.scalar(select(User).where(User.email == email))
        if u and u.id != exclude_id:
            raise HTTPException(409, "Email đã tồn tại")


def create(db: Session, data) -> User:      # dùng cho cả RegisterIn và UserCreate
    _check_duplicate(db, data.phone, data.email)
    user = User(full_name=data.full_name, phone=data.phone, email=data.email,
                password_hash=hash_password(data.password), role=data.role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def list_all(db: Session, skip: int, limit: int, role: str | None = None):
    q = select(User).order_by(User.id).offset(skip).limit(limit)
    if role:
        q = q.where(User.role == role)
    return db.scalars(q).all()


def get(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "Không tìm thấy người dùng")
    return user


def update(db: Session, user_id: int, data) -> User:
    user = get(db, user_id)
    _check_duplicate(db, data.phone, data.email, exclude_id=user_id)
    user.full_name = data.full_name
    user.phone = data.phone
    user.email = data.email
    user.role = data.role
    user.is_active = data.is_active
    db.commit()
    db.refresh(user)
    return user


def delete(db: Session, user_id: int) -> None:
    user = get(db, user_id)
    try:
        db.delete(user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Người dùng đã có dữ liệu liên quan, hãy vô hiệu hóa (is_active = false) thay vì xóa")
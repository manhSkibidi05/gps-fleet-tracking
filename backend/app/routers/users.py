from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas import Role, UserCreate, UserOut, UserUpdate
from app.services import user_service

router = APIRouter(prefix="/users", tags=["Users"])
admin_only = require_role("ADMIN")


@router.post("", response_model=UserOut, status_code=201)
def create_user(data: UserCreate, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return user_service.create(db, data)


@router.get("", response_model=list[UserOut])
def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    role: Role | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    return user_service.list_all(db, skip, limit, role)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    if current.role != "ADMIN" and current.id != user_id:
        raise HTTPException(403, "Không đủ quyền truy cập")
    return user_service.get(db, user_id)


@router.put("/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return user_service.update(db, user_id, data)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db), current: User = Depends(admin_only)):
    if current.id == user_id:
        raise HTTPException(400, "Không thể tự xóa tài khoản đang đăng nhập")
    user_service.delete(db, user_id)
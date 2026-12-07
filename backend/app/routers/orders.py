from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas import OrderCreate, OrderOut, OrderStatus, OrderUpdate
from app.services import order_service

router = APIRouter(prefix="/orders", tags=["Orders"])
customer_or_admin = require_role("CUSTOMER", "ADMIN")


@router.post("", response_model=OrderOut, status_code=201)
def create_order(data: OrderCreate, db: Session = Depends(get_db), current: User = Depends(customer_or_admin)):
    return order_service.create(db, data, current)


@router.get("", response_model=list[OrderOut])
def list_orders(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: OrderStatus | None = None,
    customer_id: int | None = None,
    driver_id: int | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    return order_service.list_all(db, current, skip, limit, status, customer_id, driver_id)


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    return order_service.get(db, order_id, current)


@router.put("/{order_id}", response_model=OrderOut)
def update_order(order_id: int, data: OrderUpdate, db: Session = Depends(get_db),
                 current: User = Depends(customer_or_admin)):
    return order_service.update(db, order_id, data, current)


@router.delete("/{order_id}", status_code=204)
def cancel_order(order_id: int, db: Session = Depends(get_db), current: User = Depends(customer_or_admin)):
    order_service.cancel(db, order_id, current)
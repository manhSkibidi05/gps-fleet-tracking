from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas import (AssignIn, EstimateIn, EstimateOut, OrderCreate, OrderOut, OrderStatus,
                         OrderStatusIn, OrderUpdate, RouteOut, TrackingOut)
from app.services import order_service

router = APIRouter(prefix="/orders", tags=["Orders"])
customer_or_admin = require_role("CUSTOMER", "ADMIN")
admin_only = require_role("ADMIN")
driver_only = require_role("DRIVER")


# ---------------------------------------------------------------- CRUD (Tuần 6)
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


# ---------------------------------------------------------------- Nghiệp vụ (Tuần 7)
@router.post("/estimate", response_model=EstimateOut)
def estimate_order(data: EstimateIn, db: Session = Depends(get_db), _: User = Depends(customer_or_admin)):
    return order_service.estimate(db, data)


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    return order_service.get(db, order_id, current)


@router.get("/{order_id}/route", response_model=RouteOut)
def get_order_route(order_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    return order_service.route(db, order_id, current)


@router.get("/{order_id}/tracking", response_model=TrackingOut)
def get_order_tracking(order_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    return order_service.tracking(db, order_id, current)


@router.put("/{order_id}", response_model=OrderOut)
def update_order(order_id: int, data: OrderUpdate, db: Session = Depends(get_db),
                 current: User = Depends(customer_or_admin)):
    return order_service.update(db, order_id, data, current)


@router.delete("/{order_id}", status_code=204)
def cancel_order(order_id: int, db: Session = Depends(get_db), current: User = Depends(customer_or_admin)):
    order_service.cancel(db, order_id, current)


@router.post("/{order_id}/assign", response_model=OrderOut)
def assign_order(order_id: int, data: AssignIn, db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    return order_service.assign(db, order_id, data.driver_id, admin)


@router.post("/{order_id}/auto-assign", response_model=OrderOut)
def auto_assign_order(order_id: int, radius_m: int = Query(5000, ge=1, le=20000),
                      db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    return order_service.auto_assign(db, order_id, radius_m, admin)


@router.patch("/{order_id}/status", response_model=OrderOut)
def change_order_status(order_id: int, data: OrderStatusIn, db: Session = Depends(get_db),
                        current: User = Depends(driver_only)):
    return order_service.change_status(db, order_id, data.status, current)


@router.post("/{order_id}/reject", response_model=OrderOut)
def reject_order(order_id: int, db: Session = Depends(get_db), current: User = Depends(driver_only)):
    return order_service.reject(db, order_id, current)
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas import FareConfigOut, FareConfigUpdate
from app.services import fare_service

router = APIRouter(prefix="/fare-configs", tags=["Fare configs"])
admin_only = require_role("ADMIN")


@router.get("", response_model=list[FareConfigOut])
def list_fare_configs(active_only: bool = False, db: Session = Depends(get_db),
                      _: User = Depends(get_current_user)):
    return fare_service.list_all(db, active_only)


@router.put("/{config_id}", response_model=FareConfigOut)
def update_fare_config(config_id: int, data: FareConfigUpdate, db: Session = Depends(get_db),
                       _: User = Depends(admin_only)):
    return fare_service.update(db, config_id, data)
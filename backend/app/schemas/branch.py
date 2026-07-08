from pydantic import BaseModel
from typing import Optional, List, Any
from datetime import datetime, date
import uuid


class BranchBase(BaseModel):
    name: str
    code: str
    city: str
    region: str
    address: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_active: bool = True


class BranchCreate(BranchBase):
    pass


class BranchUpdate(BaseModel):
    name: Optional[str] = None
    city: Optional[str] = None
    region: Optional[str] = None
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_active: Optional[bool] = None


class BranchResponse(BranchBase):
    id: uuid.UUID
    created_at: datetime
    model_config = {"from_attributes": True}


class FootfallRecordResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    timestamp: datetime
    visitor_count: int
    hour_of_day: int
    day_of_week: int
    is_holiday: bool
    wait_time_minutes: Optional[float] = None
    service_time_minutes: Optional[float] = None
    model_config = {"from_attributes": True}


class TransactionResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    transaction_type: str
    amount: Optional[float] = None
    duration_minutes: int
    timestamp: datetime
    teller_id: Optional[str] = None
    model_config = {"from_attributes": True}


class StaffScheduleResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    date: date
    staff_on_duty: int
    tellers_active: int
    managers_present: int
    shift: str
    model_config = {"from_attributes": True}


class PaginatedResponse(BaseModel):
    items: List[Any]
    total: int
    page: int
    page_size: int
    total_pages: int

from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from datetime import datetime


class KPISummary(BaseModel):
    total_footfall_today: int
    avg_wait_time_minutes: float
    transactions_today: int
    staff_utilization_pct: float
    active_branches: int
    active_alerts: int
    footfall_change_pct: float
    transaction_change_pct: float


class HourlyFootfall(BaseModel):
    hour: int
    timestamp: datetime
    visitor_count: int
    branch_id: Optional[str] = None
    branch_name: Optional[str] = None


class Alert(BaseModel):
    id: str
    branch_id: str
    branch_name: str
    alert_type: str
    severity: str
    message: str
    value: Optional[float] = None
    threshold: Optional[float] = None
    timestamp: datetime


class BranchBenchmark(BaseModel):
    branch_id: str
    branch_name: str
    city: str
    region: str
    footfall_today: int
    avg_wait_time: float
    transactions_today: int
    staff_utilization_pct: float
    performance_score: float
    rank: int


class TransactionSummary(BaseModel):
    transaction_type: str
    count: int
    percentage: float
    avg_duration_minutes: float


class StaffUtilization(BaseModel):
    branch_id: str
    branch_name: str
    staff_on_duty: int
    tellers_active: int
    utilization_pct: float
    visitors_per_teller: float

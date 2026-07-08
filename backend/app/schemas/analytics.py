from __future__ import annotations
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from datetime import date, datetime
import uuid


# ── Token CSV (Part 1) ──────────────────────────────────────────────────────

class TokenHourSummary(BaseModel):
    hour: int
    timestamp: str
    visitor_count: int
    avg_wait_minutes: float
    token_count: int


class TokenUploadPreview(BaseModel):
    date: str
    total_tokens: int
    hours_covered: int
    hourly_breakdown: List[TokenHourSummary]


class TokenConfirmRequest(BaseModel):
    date: str
    is_holiday: bool
    hourly_data: List[TokenHourSummary]


class TokenConfirmResponse(BaseModel):
    inserted: int
    message: str
    retrain_triggered: bool


# ── ML Model Comparison (Part 2) ────────────────────────────────────────────

class MLModelResultResponse(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    model_name: str
    rmse: float
    mae: float
    r2_score: float
    mape: Optional[float] = None
    is_best: bool
    data_points: Optional[int]
    feature_importance: Optional[Dict[str, float]]
    test_predictions: Optional[Dict[str, Any]] = None
    trained_at: datetime

    class Config:
        from_attributes = True


class MLRetrainResponse(BaseModel):
    message: str
    branch_id: str
    models_trained: int
    best_model: str
    best_rmse: float


# ── Branch Analytics (Part 3) ────────────────────────────────────────────────

class BranchAnalyticsRow(BaseModel):
    branch_id: Optional[str] = None
    branch_name: Optional[str] = None
    date: date
    new_accounts_opened: Optional[int] = None
    total_deposits_pkr: Optional[float] = None
    total_withdrawals_pkr: Optional[float] = None
    loans_disbursed_count: Optional[int] = None
    loans_disbursed_amount_pkr: Optional[float] = None
    loan_recoveries_pkr: Optional[float] = None
    total_transactions: Optional[int] = None
    active_customers: Optional[int] = None
    ntb_customers: Optional[int] = None
    dormant_accounts: Optional[int] = None
    complaints_received: Optional[int] = None
    complaints_resolved: Optional[int] = None
    credit_cards_issued: Optional[int] = None
    mobile_banking_enrollments: Optional[int] = None
    teller_count: Optional[int] = None
    target_deposits_pkr: Optional[float] = None
    target_loans_pkr: Optional[float] = None
    fee_income_pkr: Optional[float] = None
    cash_discrepancy_incidents: Optional[int] = None
    kyc_complete_pct: Optional[float] = None
    npl_ratio: Optional[float] = None
    casa_ratio: Optional[float] = None


class BranchAnalyticsResponse(BranchAnalyticsRow):
    id: uuid.UUID
    created_at: datetime

    class Config:
        from_attributes = True


class BranchAnalyticsUploadResponse(BaseModel):
    inserted: int
    updated: int
    errors: List[str]
    preview: List[BranchAnalyticsRow]


class BranchAnalyticsKPIs(BaseModel):
    new_accounts_opened: float
    total_deposits_pkr: float
    total_withdrawals_pkr: float
    net_position_pkr: float
    loans_disbursed_count: float
    loans_disbursed_amount_pkr: float
    loan_recovery_rate_pct: Optional[float]
    total_transactions: float
    active_customers: float
    complaints_resolution_rate_pct: Optional[float]
    deposit_target_achievement_pct: Optional[float]
    loan_target_achievement_pct: Optional[float]
    casa_ratio: Optional[float]
    npl_ratio: Optional[float]
    record_count: int


class AnalyticsChartPoint(BaseModel):
    date: str
    total_deposits_pkr: Optional[float] = None
    total_withdrawals_pkr: Optional[float] = None
    new_accounts_opened: Optional[float] = None
    total_transactions: Optional[float] = None
    loans_disbursed_amount_pkr: Optional[float] = None
    loan_recoveries_pkr: Optional[float] = None
    complaints_received: Optional[float] = None
    complaints_resolved: Optional[float] = None
    active_customers: Optional[float] = None
    target_deposits_pkr: Optional[float] = None
    target_loans_pkr: Optional[float] = None

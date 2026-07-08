import uuid
from datetime import datetime, date
from typing import Optional

from sqlalchemy import String, Boolean, Float, Integer, Date, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class MLModelResult(Base):
    __tablename__ = "ml_model_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    rmse: Mapped[float] = mapped_column(Float, nullable=False)
    mae: Mapped[float] = mapped_column(Float, nullable=False)
    r2_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_best: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    model_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    mape: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    model_params: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    feature_importance: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    test_predictions: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    data_points: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class BranchAnalytics(Base):
    __tablename__ = "branch_analytics"
    __table_args__ = (
        UniqueConstraint("branch_id", "date", name="uq_branch_analytics_branch_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    new_accounts_opened: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_deposits_pkr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_withdrawals_pkr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    loans_disbursed_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    loans_disbursed_amount_pkr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    loan_recoveries_pkr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_transactions: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    active_customers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ntb_customers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    dormant_accounts: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    complaints_received: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    complaints_resolved: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    credit_cards_issued: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    mobile_banking_enrollments: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    teller_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    target_deposits_pkr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    target_loans_pkr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fee_income_pkr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cash_discrepancy_incidents: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    kyc_complete_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    npl_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    casa_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

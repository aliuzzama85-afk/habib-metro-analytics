"""Add ML model results and branch analytics tables.

Revision ID: 003_add_analytics_tables
Revises: 002_add_forecast_metrics
Create Date: 2026-04-21
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = "003_add_analytics_tables"
down_revision = "002_add_forecast_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ml_model_results",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("branch_id", UUID(as_uuid=True), sa.ForeignKey("branches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_name", sa.String(50), nullable=False),
        sa.Column("rmse", sa.Float(), nullable=False),
        sa.Column("mae", sa.Float(), nullable=False),
        sa.Column("r2_score", sa.Float(), nullable=False),
        sa.Column("is_best", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("model_path", sa.String(500), nullable=True),
        sa.Column("model_params", JSONB(), nullable=True),
        sa.Column("feature_importance", JSONB(), nullable=True),
        sa.Column("data_points", sa.Integer(), nullable=True),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_ml_model_results_branch_id", "ml_model_results", ["branch_id"])
    op.create_index("ix_ml_model_results_model_name", "ml_model_results", ["model_name"])
    op.create_index("ix_ml_model_results_is_best", "ml_model_results", ["is_best"])

    op.create_table(
        "branch_analytics",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("branch_id", UUID(as_uuid=True), sa.ForeignKey("branches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("new_accounts_opened", sa.Integer(), nullable=True),
        sa.Column("total_deposits_pkr", sa.Float(), nullable=True),
        sa.Column("total_withdrawals_pkr", sa.Float(), nullable=True),
        sa.Column("loans_disbursed_count", sa.Integer(), nullable=True),
        sa.Column("loans_disbursed_amount_pkr", sa.Float(), nullable=True),
        sa.Column("loan_recoveries_pkr", sa.Float(), nullable=True),
        sa.Column("total_transactions", sa.Integer(), nullable=True),
        sa.Column("active_customers", sa.Integer(), nullable=True),
        sa.Column("ntb_customers", sa.Integer(), nullable=True),
        sa.Column("dormant_accounts", sa.Integer(), nullable=True),
        sa.Column("complaints_received", sa.Integer(), nullable=True),
        sa.Column("complaints_resolved", sa.Integer(), nullable=True),
        sa.Column("credit_cards_issued", sa.Integer(), nullable=True),
        sa.Column("mobile_banking_enrollments", sa.Integer(), nullable=True),
        sa.Column("teller_count", sa.Integer(), nullable=True),
        sa.Column("target_deposits_pkr", sa.Float(), nullable=True),
        sa.Column("target_loans_pkr", sa.Float(), nullable=True),
        sa.Column("fee_income_pkr", sa.Float(), nullable=True),
        sa.Column("cash_discrepancy_incidents", sa.Integer(), nullable=True),
        sa.Column("kyc_complete_pct", sa.Float(), nullable=True),
        sa.Column("npl_ratio", sa.Float(), nullable=True),
        sa.Column("casa_ratio", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("branch_id", "date", name="uq_branch_analytics_branch_date"),
    )
    op.create_index("ix_branch_analytics_branch_id", "branch_analytics", ["branch_id"])
    op.create_index("ix_branch_analytics_date", "branch_analytics", ["date"])


def downgrade() -> None:
    op.drop_table("branch_analytics")
    op.drop_table("ml_model_results")

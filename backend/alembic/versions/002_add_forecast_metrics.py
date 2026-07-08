"""Add rmse, mape, model_params columns to forecast_results.

Revision ID: 002_add_forecast_metrics
Revises: 001_initial_schema
Create Date: 2026-04-16
"""
from alembic import op
import sqlalchemy as sa

revision = "002_add_forecast_metrics"
down_revision = "001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("forecast_results", sa.Column("rmse", sa.Float(), nullable=True))
    op.add_column("forecast_results", sa.Column("mape", sa.Float(), nullable=True))
    op.add_column("forecast_results", sa.Column("model_params", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("forecast_results", "model_params")
    op.drop_column("forecast_results", "mape")
    op.drop_column("forecast_results", "rmse")

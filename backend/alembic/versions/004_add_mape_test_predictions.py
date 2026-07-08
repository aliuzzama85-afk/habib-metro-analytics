"""Add mape and test_predictions to ml_model_results.

Revision ID: 004_add_mape_test_predictions
Revises: 003_add_analytics_tables
Create Date: 2026-04-21
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "004_add_mape_test_predictions"
down_revision = "003_add_analytics_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ml_model_results", sa.Column("mape", sa.Float(), nullable=True))
    op.add_column("ml_model_results", sa.Column("test_predictions", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("ml_model_results", "test_predictions")
    op.drop_column("ml_model_results", "mape")

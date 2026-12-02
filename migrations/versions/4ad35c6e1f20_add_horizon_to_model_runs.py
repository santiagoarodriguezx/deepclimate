"""add horizon to model registry runs

Revision ID: 4ad35c6e1f20
Revises: 2e91030f7693
Create Date: 2026-12-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4ad35c6e1f20"
down_revision: Union[str, Sequence[str], None] = "2e91030f7693"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable horizon metadata; old models stay explicitly unvalidated."""
    op.add_column("model_runs", sa.Column("horizon_hours", sa.Integer(), nullable=True))
    op.create_index("ix_model_runs_horizon_hours", "model_runs", ["horizon_hours"])


def downgrade() -> None:
    """Remove horizon metadata while leaving model artifacts and observations intact."""
    op.drop_index("ix_model_runs_horizon_hours", table_name="model_runs")
    op.drop_column("model_runs", "horizon_hours")

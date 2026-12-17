"""Add persistent market read cache.

Revision ID: 20261217_0009
Revises: 20261217_0008
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261217_0009"
down_revision: Union[str, None] = "20261217_0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "market_read_cache",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("cache_key", sa.String(length=128), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_market_read_cache_cache_key",
        "market_read_cache",
        ["cache_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_market_read_cache_cache_key", table_name="market_read_cache")
    op.drop_table("market_read_cache")

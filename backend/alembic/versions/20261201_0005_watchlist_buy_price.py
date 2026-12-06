"""Add an optional buy price to watchlist items.

Revision ID: 20261201_0005
Revises: 20261201_0004
Create Date: 2026-12-01 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261201_0005"
down_revision: Union[str, None] = "20261201_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "watchlist_items",
        sa.Column("buy_price", sa.Numeric(precision=18, scale=6), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("watchlist_items", "buy_price")

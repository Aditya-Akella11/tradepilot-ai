"""Signal snapshots audit trail

Revision ID: 20261201_0002
Revises: 20261201_0001
Create Date: 2026-12-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261201_0002"
down_revision: Union[str, None] = "20261201_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "signal_snapshots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("bar_date", sa.Date(), nullable=False),
        sa.Column("total_score", sa.Integer(), nullable=False),
        sa.Column("signal", sa.String(length=16), nullable=False),
        sa.Column("trend_bias", sa.String(length=16), nullable=False),
        sa.Column("factors", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticker", "bar_date", name="uq_signal_snapshots_ticker_date"),
    )
    op.create_index("ix_signal_snapshots_ticker", "signal_snapshots", ["ticker"], unique=False)
    op.create_index("ix_signal_snapshots_bar_date", "signal_snapshots", ["bar_date"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_signal_snapshots_bar_date", table_name="signal_snapshots")
    op.drop_index("ix_signal_snapshots_ticker", table_name="signal_snapshots")
    op.drop_table("signal_snapshots")

"""Mark delisted stock profiles inactive.

Revision ID: 20261217_0008
Revises: 20261215_0007
Create Date: 2026-12-17 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261217_0008"
down_revision: Union[str, None] = "20261215_0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "stock_profiles",
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.execute(
        "UPDATE stock_profiles SET is_active = false "
        "WHERE ticker IN ('EA', 'WBD', 'TECH', 'AES')"
    )


def downgrade() -> None:
    op.drop_column("stock_profiles", "is_active")

"""Store market capitalisation as a numeric billions value for screener filters.

Revision ID: 20261201_0004
Revises: 20261201_0003
Create Date: 2026-12-01 00:00:00.000000
"""
import re
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261201_0004"
down_revision: Union[str, None] = "20261201_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_CAP_PATTERN = re.compile(r"^\s*\$?\s*([\d,]+(?:\.\d+)?)\s*([TBM])\s*$", re.IGNORECASE)


def _legacy_cap_billions(value: str) -> float | None:
    match = _CAP_PATTERN.fullmatch(value)
    if match is None:
        return None
    amount = float(match.group(1).replace(",", ""))
    suffix = match.group(2).upper()
    if suffix == "T":
        return amount * 1_000
    if suffix == "B":
        return amount
    return amount / 1_000


def upgrade() -> None:
    op.add_column(
        "stock_profiles",
        sa.Column("market_cap_billions", sa.Float(), nullable=True),
    )
    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, market_cap FROM stock_profiles")
    ).mappings()
    for row in rows:
        value = _legacy_cap_billions(row["market_cap"])
        if value is not None:
            connection.execute(
                sa.text(
                    "UPDATE stock_profiles SET market_cap_billions = :value WHERE id = :id"
                ),
                {"value": value, "id": row["id"]},
            )


def downgrade() -> None:
    op.drop_column("stock_profiles", "market_cap_billions")

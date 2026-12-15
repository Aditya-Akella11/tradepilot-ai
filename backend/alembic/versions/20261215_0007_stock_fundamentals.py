"""Add latest stored fundamentals per ticker.

Revision ID: 20261215_0007
Revises: 20261206_0006
Create Date: 2026-12-15 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261215_0007"
down_revision: Union[str, None] = "20261206_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stock_fundamentals",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revenue_growth_ttm_yoy", sa.Float(), nullable=True),
        sa.Column("revenue_growth_3y", sa.Float(), nullable=True),
        sa.Column("revenue_growth_5y", sa.Float(), nullable=True),
        sa.Column("eps_growth_ttm_yoy", sa.Float(), nullable=True),
        sa.Column("net_income_growth", sa.Float(), nullable=True),
        sa.Column("fcf_growth", sa.Float(), nullable=True),
        sa.Column("gross_margin_ttm", sa.Float(), nullable=True),
        sa.Column("operating_margin_ttm", sa.Float(), nullable=True),
        sa.Column("net_margin_ttm", sa.Float(), nullable=True),
        sa.Column("ebitda_margin_ttm", sa.Float(), nullable=True),
        sa.Column("roe_ttm", sa.Float(), nullable=True),
        sa.Column("roa_ttm", sa.Float(), nullable=True),
        sa.Column("roi_ttm", sa.Float(), nullable=True),
        sa.Column("operating_cash_flow", sa.Float(), nullable=True),
        sa.Column("free_cash_flow", sa.Float(), nullable=True),
        sa.Column("free_cash_flow_per_share", sa.Float(), nullable=True),
        sa.Column("free_cash_flow_margin", sa.Float(), nullable=True),
        sa.Column("cash_conversion", sa.Float(), nullable=True),
        sa.Column("capex_percent_revenue", sa.Float(), nullable=True),
        sa.Column("cash", sa.Float(), nullable=True),
        sa.Column("total_debt", sa.Float(), nullable=True),
        sa.Column("net_debt", sa.Float(), nullable=True),
        sa.Column("debt_to_equity", sa.Float(), nullable=True),
        sa.Column("net_debt_to_ebitda", sa.Float(), nullable=True),
        sa.Column("interest_coverage", sa.Float(), nullable=True),
        sa.Column("current_ratio", sa.Float(), nullable=True),
        sa.Column("quick_ratio", sa.Float(), nullable=True),
        sa.Column("pe_ttm", sa.Float(), nullable=True),
        sa.Column("forward_pe", sa.Float(), nullable=True),
        sa.Column("peg_ttm", sa.Float(), nullable=True),
        sa.Column("price_to_sales_ttm", sa.Float(), nullable=True),
        sa.Column("ev_sales", sa.Float(), nullable=True),
        sa.Column("price_to_book", sa.Float(), nullable=True),
        sa.Column("ev_ebitda_ttm", sa.Float(), nullable=True),
        sa.Column("earnings_yield", sa.Float(), nullable=True),
        sa.Column("free_cash_flow_yield", sa.Float(), nullable=True),
        sa.Column("dividend_yield", sa.Float(), nullable=True),
        sa.Column("dividend_payout_ratio", sa.Float(), nullable=True),
        sa.Column("dividend_growth", sa.Float(), nullable=True),
        sa.Column("share_count_change", sa.Float(), nullable=True),
        sa.Column("eps_ttm", sa.Float(), nullable=True),
        sa.Column("net_income_per_share", sa.Float(), nullable=True),
        sa.Column("revenue_per_share", sa.Float(), nullable=True),
        sa.Column("book_value_per_share", sa.Float(), nullable=True),
        sa.Column("cash_per_share", sa.Float(), nullable=True),
        sa.Column("enterprise_value", sa.Float(), nullable=True),
        sa.Column("shares_outstanding", sa.Float(), nullable=True),
        sa.Column("beta", sa.Float(), nullable=True),
        sa.UniqueConstraint("ticker", name="uq_stock_fundamentals_ticker"),
    )
    op.create_index("ix_stock_fundamentals_ticker", "stock_fundamentals", ["ticker"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_stock_fundamentals_ticker", table_name="stock_fundamentals")
    op.drop_table("stock_fundamentals")

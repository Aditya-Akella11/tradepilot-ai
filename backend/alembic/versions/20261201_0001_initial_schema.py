"""Initial TradePilot AI schema

Revision ID: 20261201_0001
Revises:
Create Date: 2026-12-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261201_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "allowed_email_domains",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("max_accounts", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_allowed_email_domains_domain", "allowed_email_domains", ["domain"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column("is_admin", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_domain", "users", ["domain"], unique=False)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "watchlist_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "ticker", name="uq_watchlist_user_ticker"),
    )
    op.create_index("ix_watchlist_items_ticker", "watchlist_items", ["ticker"], unique=False)
    op.create_index("ix_watchlist_items_user_id", "watchlist_items", ["user_id"], unique=False)

    op.create_table(
        "portfolio_holdings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("shares", sa.Float(), nullable=False),
        sa.Column("purchase_price", sa.Float(), nullable=False),
        sa.Column("notes", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_portfolio_holdings_ticker", "portfolio_holdings", ["ticker"], unique=False)
    op.create_index("ix_portfolio_holdings_user_id", "portfolio_holdings", ["user_id"], unique=False)

    op.create_table(
        "price_bars_daily",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("open", sa.Float(), nullable=False),
        sa.Column("high", sa.Float(), nullable=False),
        sa.Column("low", sa.Float(), nullable=False),
        sa.Column("close", sa.Float(), nullable=False),
        sa.Column("volume", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticker", "date", name="uq_price_bars_daily_ticker_date"),
    )
    op.create_index("ix_price_bars_daily_date", "price_bars_daily", ["date"], unique=False)
    op.create_index("ix_price_bars_daily_ticker", "price_bars_daily", ["ticker"], unique=False)

    op.create_table(
        "api_fetch_log",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(length=32), nullable=False),
        sa.Column("fetch_type", sa.String(length=32), nullable=False),
        sa.Column("adapter_name", sa.String(length=64), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=True),
        sa.Column("date_to", sa.Date(), nullable=True),
        sa.Column("bars_saved", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_api_fetch_log_ticker", "api_fetch_log", ["ticker"], unique=False)

    op.create_table(
        "stock_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("sector", sa.String(length=120), nullable=False),
        sa.Column("market_cap", sa.String(length=32), nullable=False),
        sa.Column("pe_ratio", sa.String(length=32), nullable=False),
        sa.Column("dividend_yield", sa.String(length=32), nullable=False),
        sa.Column("exchange", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("currency", sa.String(length=16), nullable=False, server_default=""),
        sa.Column("web_url", sa.String(length=300), nullable=False, server_default=""),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stock_profiles_ticker", "stock_profiles", ["ticker"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_stock_profiles_ticker", table_name="stock_profiles")
    op.drop_table("stock_profiles")
    op.drop_index("ix_api_fetch_log_ticker", table_name="api_fetch_log")
    op.drop_table("api_fetch_log")
    op.drop_index("ix_price_bars_daily_ticker", table_name="price_bars_daily")
    op.drop_index("ix_price_bars_daily_date", table_name="price_bars_daily")
    op.drop_table("price_bars_daily")
    op.drop_index("ix_portfolio_holdings_user_id", table_name="portfolio_holdings")
    op.drop_index("ix_portfolio_holdings_ticker", table_name="portfolio_holdings")
    op.drop_table("portfolio_holdings")
    op.drop_index("ix_watchlist_items_user_id", table_name="watchlist_items")
    op.drop_index("ix_watchlist_items_ticker", table_name="watchlist_items")
    op.drop_table("watchlist_items")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_domain", table_name="users")
    op.drop_table("users")
    op.drop_index("ix_allowed_email_domains_domain", table_name="allowed_email_domains")
    op.drop_table("allowed_email_domains")

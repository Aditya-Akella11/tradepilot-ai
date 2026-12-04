"""Drop allowed_email_domains - signup domains are env-only now

The signup allowlist is configuration, not data: the API reads it at
runtime from the ALLOWED_DOMAINS variable in backend/.env and counts
usage from the users table. The allowed_email_domains table is no
longer read or written by the application, so it is dropped here.
Deployments that never created it (fresh installs on the new code)
skip the drop via the inspector check, which keeps this migration
safe on both SQLite and PostgreSQL.

Revision ID: 20261201_0003
Revises: 20261201_0002
Create Date: 2026-12-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261201_0003"
down_revision: Union[str, None] = "20261201_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "allowed_email_domains"
INDEX = "ix_allowed_email_domains_domain"


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if TABLE not in inspector.get_table_names():
        return
    existing_indexes = {idx["name"] for idx in inspector.get_indexes(TABLE)}
    if INDEX in existing_indexes:
        op.drop_index(INDEX, table_name=TABLE)
    op.drop_table(TABLE)


def downgrade() -> None:
    # Recreates the (now unused) table so the migration chain stays
    # reversible; any domain rows it held are NOT restored - the
    # allowlist lives in ALLOWED_DOMAINS, not in the database.
    inspector = sa.inspect(op.get_bind())
    if TABLE in inspector.get_table_names():
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("max_accounts", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(INDEX, TABLE, ["domain"], unique=True)

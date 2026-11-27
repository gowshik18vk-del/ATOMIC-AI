"""Add user_accounts table and usage_ledger.credits_charged for credit & referral system."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_credits_auth_referrals"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "usage_ledger",
        sa.Column("credits_charged", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "user_accounts",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("name", sa.String(160), nullable=False, server_default="Workspace User"),
        sa.Column("avatar_url", sa.String(500), nullable=True),
        sa.Column("auth_provider", sa.String(32), nullable=False, server_default="guest"),
        sa.Column("is_owner", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_unlimited", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("daily_credit_limit", sa.Integer(), nullable=False, server_default="5000"),
        sa.Column("referral_code", sa.String(32), nullable=False),
        sa.Column("referred_by_code", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_accounts_email", "user_accounts", ["email"], unique=True)
    op.create_index("ix_user_accounts_referral_code", "user_accounts", ["referral_code"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_user_accounts_referral_code", table_name="user_accounts")
    op.drop_index("ix_user_accounts_email", table_name="user_accounts")
    op.drop_table("user_accounts")
    op.drop_column("usage_ledger", "credits_charged")

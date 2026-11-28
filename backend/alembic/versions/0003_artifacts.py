"""Add artifacts table for interactive website, game, and app previews."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_artifacts"
down_revision: Union[str, None] = "0002_credits_auth_referrals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "artifacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.String(36),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "message_id",
            sa.String(36),
            sa.ForeignKey("messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("project_type", sa.String(32), nullable=False, server_default="website"),
        sa.Column("runtime_type", sa.String(32), nullable=False, server_default="html"),
        sa.Column("entry_file", sa.String(120), nullable=False, server_default="index.html"),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("parent_artifact_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_artifacts_conversation_id", "artifacts", ["conversation_id"])
    op.create_index("ix_artifacts_message_id", "artifacts", ["message_id"], unique=True)
    op.create_index("ix_artifacts_conv_created", "artifacts", ["conversation_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_artifacts_conv_created", table_name="artifacts")
    op.drop_index("ix_artifacts_message_id", table_name="artifacts")
    op.drop_index("ix_artifacts_conversation_id", table_name="artifacts")
    op.drop_table("artifacts")

"""Add user-controlled memory item storage."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_user_memory_items"
down_revision: Union[str, None] = "0003_assessment_media"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_memory_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("source_type", sa.String(length=30), server_default="user_entered", nullable=False),
        sa.Column("source_session_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["source_session_id", "user_id"],
            ["wellbeing_sessions.id", "wellbeing_sessions.user_id"],
            name="fk_user_memory_items_source_owner",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_memory_items_user_id", "user_memory_items", ["user_id"])
    op.create_index(
        "ix_user_memory_items_source_session_id",
        "user_memory_items",
        ["source_session_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_user_memory_items_source_session_id", table_name="user_memory_items")
    op.drop_index("ix_user_memory_items_user_id", table_name="user_memory_items")
    op.drop_table("user_memory_items")
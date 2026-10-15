"""Add emotion entry tracking for daily mood logging."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0005_emotion_entries"
down_revision: Union[str, None] = "0004_user_memory_items"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "emotion_entries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("emotion", sa.String(length=50), nullable=False),
        sa.Column("intensity", sa.Integer(), server_default=sa.text("5"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("tags", postgresql.JSON(astext_type=sa.Text()), server_default=sa.text("'[]'::json"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "date", name="uq_emotion_entries_user_date"),
    )
    op.create_index("ix_emotion_entries_user_id", "emotion_entries", ["user_id"])
    op.create_index("ix_emotion_entries_date", "emotion_entries", ["date"])


def downgrade() -> None:
    op.drop_index("ix_emotion_entries_date", table_name="emotion_entries")
    op.drop_index("ix_emotion_entries_user_id", table_name="emotion_entries")
    op.drop_table("emotion_entries")
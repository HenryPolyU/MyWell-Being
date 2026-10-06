"""Persist assessment payloads and metadata for private media files."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_assessment_media"
down_revision: Union[str, None] = "0002_conversation_transcript"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "wellbeing_sessions",
        sa.Column("input_data", sa.JSON(), server_default=sa.text("'{}'"), nullable=False),
    )
    op.add_column(
        "wellbeing_sessions",
        sa.Column("result_data", sa.JSON(), server_default=sa.text("'{}'"), nullable=False),
    )
    op.create_table(
        "media_artifacts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("session_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("media_role", sa.String(length=40), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["wellbeing_sessions.id", "wellbeing_sessions.user_id"],
            name="fk_media_artifacts_session_owner",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
        sa.UniqueConstraint("session_id", "media_role", name="uq_media_artifacts_session_role"),
    )
    op.create_index("ix_media_artifacts_session_id", "media_artifacts", ["session_id"])
    op.create_index("ix_media_artifacts_user_id", "media_artifacts", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_media_artifacts_user_id", table_name="media_artifacts")
    op.drop_index("ix_media_artifacts_session_id", table_name="media_artifacts")
    op.drop_table("media_artifacts")
    op.drop_column("wellbeing_sessions", "result_data")
    op.drop_column("wellbeing_sessions", "input_data")
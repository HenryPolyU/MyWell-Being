"""Store conversation turns on each user-owned wellbeing session."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_conversation_transcript"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "wellbeing_sessions",
        sa.Column("conversation", sa.JSON(), server_default=sa.text("'[]'"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("wellbeing_sessions", "conversation")
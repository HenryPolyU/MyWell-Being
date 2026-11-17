"""Add explicit administrator permissions and credential-free operation audit."""

from alembic import op
import sqlalchemy as sa


revision = "0007_admin_accounts"
down_revision = "0006_temporary_passwords"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_admin", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table(
        "admin_account_operations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(30), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("invalid_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_admin_account_operations_actor_id", "admin_account_operations", ["actor_id"])


def downgrade() -> None:
    op.drop_table("admin_account_operations")
    op.drop_column("users", "is_admin")

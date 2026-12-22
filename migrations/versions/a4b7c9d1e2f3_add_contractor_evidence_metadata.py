"""Add site-bound contractor evidence and completion timestamps."""

from alembic import op
import sqlalchemy as sa


revision = "a4b7c9d1e2f3"
down_revision = "91c2e647ad10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("uploads", sa.Column("sha256", sa.String(length=64), nullable=True))
    op.add_column("work_orders", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("after_latitude", sa.Float(), nullable=True))
    op.add_column("work_orders", sa.Column("after_longitude", sa.Float(), nullable=True))
    op.add_column("work_orders", sa.Column("after_accuracy_m", sa.Float(), nullable=True))
    op.add_column("work_orders", sa.Column("after_captured_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("after_sha256", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("work_orders", "after_sha256")
    op.drop_column("work_orders", "after_captured_at")
    op.drop_column("work_orders", "after_accuracy_m")
    op.drop_column("work_orders", "after_longitude")
    op.drop_column("work_orders", "after_latitude")
    op.drop_column("work_orders", "completed_at")
    op.drop_column("work_orders", "started_at")
    op.drop_column("uploads", "sha256")

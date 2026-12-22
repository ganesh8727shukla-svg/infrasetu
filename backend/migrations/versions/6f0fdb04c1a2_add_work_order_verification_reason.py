"""add work order verification reason"""

from alembic import op
import sqlalchemy as sa


revision = "6f0fdb04c1a2"
down_revision = "3c49e0867ec5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("work_orders", sa.Column("verification_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("work_orders", "verification_reason")

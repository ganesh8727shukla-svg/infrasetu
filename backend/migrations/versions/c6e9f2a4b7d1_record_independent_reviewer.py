"""Record final verifier and separate sampled inspection review.

Revision ID: c6e9f2a4b7d1
Revises: b5d8e1a4c9f2
"""

from alembic import op
import sqlalchemy as sa

revision = "c6e9f2a4b7d1"
down_revision = "b5d8e1a4c9f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("work_orders", sa.Column("verification_by", sa.String(length=64), nullable=True))
    op.add_column("work_orders", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("work_orders", "verified_at")
    op.drop_column("work_orders", "verification_by")

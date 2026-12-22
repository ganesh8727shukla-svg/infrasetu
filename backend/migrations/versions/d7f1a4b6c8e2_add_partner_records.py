"""Store partner records and their source.

Revision ID: d7f1a4b6c8e2
Revises: c6e9f2a4b7d1
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d7f1a4b6c8e2"
down_revision = "c6e9f2a4b7d1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "partner_records",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("source", sa.String(200), nullable=False),
        sa.Column("external_id", sa.String(150), nullable=False),
        sa.Column("asset_id", sa.String(64), sa.ForeignKey("assets.id"), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("kind", "source", "external_id"),
    )
    op.create_index("ix_partner_records_kind", "partner_records", ["kind"])


def downgrade():
    op.drop_index("ix_partner_records_kind", table_name="partner_records")
    op.drop_table("partner_records")

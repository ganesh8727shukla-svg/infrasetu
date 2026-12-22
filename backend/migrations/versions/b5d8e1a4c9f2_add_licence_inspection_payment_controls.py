"""Add licence review, inspection and payment checks.

Revision ID: b5d8e1a4c9f2
Revises: a4b7c9d1e2f3
"""

from alembic import op
import sqlalchemy as sa

revision = "b5d8e1a4c9f2"
down_revision = "a4b7c9d1e2f3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("contractors", sa.Column("license_number", sa.String(length=100), nullable=True))
    op.add_column("contractors", sa.Column("license_reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("contractors", sa.Column("license_reviewed_by", sa.String(length=64), nullable=True))
    op.add_column("contractors", sa.Column("license_review_note", sa.Text(), nullable=True))
    op.execute("UPDATE contractors SET license_status = 'UNDER REVIEW' WHERE license_number IS NULL")

    op.add_column("work_orders", sa.Column("planned_quantity", sa.Float(), nullable=True))
    op.add_column("work_orders", sa.Column("planned_unit", sa.String(length=50), nullable=True))
    op.add_column("work_orders", sa.Column("planned_materials", sa.Text(), nullable=True))
    op.add_column("work_orders", sa.Column("work_quantity", sa.Float(), nullable=True))
    op.add_column("work_orders", sa.Column("work_unit", sa.String(length=50), nullable=True))
    op.add_column("work_orders", sa.Column("actual_materials", sa.Text(), nullable=True))
    op.add_column("work_orders", sa.Column("quantity_checked", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("work_orders", sa.Column("materials_checked", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("work_orders", sa.Column("inspection_required", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("work_orders", sa.Column("inspection_status", sa.String(length=40), nullable=False, server_default="Not selected"))
    op.add_column("work_orders", sa.Column("inspection_note", sa.Text(), nullable=True))
    op.add_column("work_orders", sa.Column("inspection_by", sa.String(length=64), nullable=True))
    op.add_column("work_orders", sa.Column("inspection_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("work_orders", sa.Column("payment_readiness", sa.String(length=50), nullable=False, server_default="On hold"))
    op.execute("""
        WITH sampled AS (
            SELECT id, (priority IN ('Critical', 'High') OR random() < 0.15) AS required
            FROM work_orders
        )
        UPDATE work_orders AS wo
        SET inspection_required = sampled.required,
            inspection_status = CASE WHEN sampled.required THEN 'Required' ELSE 'Not selected' END
        FROM sampled WHERE sampled.id = wo.id
    """)


def downgrade() -> None:
    for column in ("payment_readiness", "inspection_at", "inspection_by", "inspection_note", "inspection_status", "inspection_required", "materials_checked", "quantity_checked", "actual_materials", "work_unit", "work_quantity", "planned_materials", "planned_unit", "planned_quantity"):
        op.drop_column("work_orders", column)
    for column in ("license_review_note", "license_reviewed_by", "license_reviewed_at", "license_number"):
        op.drop_column("contractors", column)

"""store complaint photo fingerprints for stable risk scoring"""

from alembic import op
import sqlalchemy as sa

revision = "91c2e647ad10"
down_revision = "6f0fdb04c1a2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("complaints", sa.Column("image_sha256", sa.String(length=64), nullable=True))
    op.create_index("ix_complaints_image_sha256", "complaints", ["image_sha256"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_complaints_image_sha256", table_name="complaints")
    op.drop_column("complaints", "image_sha256")

"""Create the STREETLANE relational foundation.

Revision ID: 20261228_0001
Revises:
"""

from alembic import op

from app.models import Base

revision = "20261228_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    raise RuntimeError(
        "The initial production schema cannot be downgraded automatically because that would delete application data. "
        "Restore a verified database backup or deploy a forward-only migration instead."
    )

"""promotion: branch moves can wait for the new academic year

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-27 13:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing rows were moved at once, so they are not pending.
    op.add_column(
        "promotion_items",
        sa.Column("move_pending", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("promotion_items", "move_pending")

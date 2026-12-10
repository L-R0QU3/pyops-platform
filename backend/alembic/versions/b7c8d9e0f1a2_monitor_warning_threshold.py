"""monitor warning threshold and check_results time index

Revision ID: b7c8d9e0f1a2
Revises: a1b2c3d4e5f6
"""

import sqlalchemy as sa
from alembic import op

revision = "b7c8d9e0f1a2"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("monitors", sa.Column("warning_threshold_ms", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "ck_monitors_warning_threshold", "monitors", "warning_threshold_ms IS NULL OR warning_threshold_ms > 0"
    )
    op.create_index("ix_check_results_checked_at", "check_results", ["checked_at"])


def downgrade() -> None:
    op.drop_index("ix_check_results_checked_at", table_name="check_results")
    op.drop_constraint("ck_monitors_warning_threshold", "monitors", type_="check")
    op.drop_column("monitors", "warning_threshold_ms")

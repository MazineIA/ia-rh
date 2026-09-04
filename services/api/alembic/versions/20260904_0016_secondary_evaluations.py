"""Preserve optional secondary evaluation results.

Revision ID: 20260904_0016
Revises: 20260904_0015
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260904_0016"
down_revision: str | None = "20260904_0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "evaluation_runs",
        sa.Column("secondary_raw_output_json", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "evaluation_runs",
        sa.Column("secondary_validated_output_json", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "evaluation_runs",
        sa.Column("secondary_validation_json", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "evaluation_runs",
        sa.Column("secondary_error_code", sa.String(80), nullable=True),
    )
    op.create_check_constraint(
        "evaluation_runs_secondary_state",
        "evaluation_runs",
        "secondary_validated_output_json IS NULL OR secondary_raw_output_json IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "evaluation_runs_secondary_state", "evaluation_runs", type_="check"
    )
    op.drop_column("evaluation_runs", "secondary_error_code")
    op.drop_column("evaluation_runs", "secondary_validation_json")
    op.drop_column("evaluation_runs", "secondary_validated_output_json")
    op.drop_column("evaluation_runs", "secondary_raw_output_json")

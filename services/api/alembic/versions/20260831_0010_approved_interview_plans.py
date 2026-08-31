"""Add immutable approved interview plan snapshots.

Revision ID: 20260831_0010
Revises: 20260831_0009
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260831_0010"
down_revision: str | None = "20260831_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "interview_plan_runs",
        sa.Column("approved_snapshot", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "interview_plan_runs",
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "interview_plan_runs",
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_interview_plan_runs_approved_by_user",
        "interview_plan_runs",
        "users",
        ["approved_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.execute(
        """CREATE FUNCTION prevent_approved_interview_plan_mutation()
        RETURNS trigger AS $$
        BEGIN
            IF lower(OLD.status) = 'approved' THEN
                RAISE EXCEPTION 'approved interview plans are immutable';
            END IF;
            RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
        END;
        $$ LANGUAGE plpgsql"""
    )
    op.execute(
        """CREATE TRIGGER interview_plan_runs_approved_immutable
        BEFORE UPDATE OR DELETE ON interview_plan_runs
        FOR EACH ROW EXECUTE FUNCTION prevent_approved_interview_plan_mutation()"""
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS interview_plan_runs_approved_immutable ON interview_plan_runs"
    )
    op.execute("DROP FUNCTION IF EXISTS prevent_approved_interview_plan_mutation()")
    op.drop_constraint(
        "fk_interview_plan_runs_approved_by_user",
        "interview_plan_runs",
        type_="foreignkey",
    )
    op.drop_column("interview_plan_runs", "approved_by_user_id")
    op.drop_column("interview_plan_runs", "approved_at")
    op.drop_column("interview_plan_runs", "approved_snapshot")

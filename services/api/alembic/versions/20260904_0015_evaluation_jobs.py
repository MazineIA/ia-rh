"""Add asynchronous evaluation jobs.

Revision ID: 20260904_0015
Revises: 20260904_0014
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260904_0015"
down_revision: str | None = "20260904_0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "evaluation_jobs",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("interview_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evaluation_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(9), server_default="queued", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="2", nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column(
            "id", postgresql.UUID(as_uuid=True), server_default=sa.text("uuidv7()"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("attempts >= 0 AND attempts <= max_attempts", name="attempts_range"),
        sa.CheckConstraint("max_attempts = 2", name="max_attempts_fixed"),
        sa.ForeignKeyConstraint(
            ["organization_id", "interview_session_id"],
            ["interview_sessions.organization_id", "interview_sessions.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "evaluation_run_id"],
            ["evaluation_runs.organization_id", "evaluation_runs.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "interview_session_id"),
    )
    op.create_index(
        "ix_evaluation_jobs_status_created_at", "evaluation_jobs", ["status", "created_at"]
    )
    op.execute("ALTER TABLE evaluation_jobs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE evaluation_jobs FORCE ROW LEVEL SECURITY")
    op.execute(
        """CREATE POLICY evaluation_jobs_tenant_isolation ON evaluation_jobs
        USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        )"""
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON evaluation_jobs TO ia_rh_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS evaluation_jobs_tenant_isolation ON evaluation_jobs")
    op.drop_table("evaluation_jobs")

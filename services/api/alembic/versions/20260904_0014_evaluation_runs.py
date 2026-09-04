"""Add immutable evidence evaluation runs.

Revision ID: 20260904_0014
Revises: 20260831_0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260904_0014"
down_revision: str | None = "20260831_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "evaluation_runs",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("application_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("interview_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rubric_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("interview_plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transcript_version", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.String(20), nullable=False),
        sa.Column("prompt_version", sa.String(60), nullable=False),
        sa.Column("provider", sa.String(60), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("model_config_json", postgresql.JSONB(), nullable=False),
        sa.Column("raw_output_json", postgresql.JSONB(), nullable=True),
        sa.Column("validated_output_json", postgresql.JSONB(), nullable=True),
        sa.Column("validation_json", postgresql.JSONB(), nullable=True),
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
        sa.CheckConstraint("transcript_version >= 1", name="evaluation_runs_transcript_version"),
        sa.CheckConstraint("version >= 1", name="evaluation_runs_version"),
        sa.CheckConstraint("attempts >= 1 AND attempts <= 2", name="evaluation_runs_attempts"),
        sa.CheckConstraint(
            "(status = 'ready' AND validated_output_json IS NOT NULL AND error_code IS NULL) OR "
            "(status = 'manual_review')",
            name="evaluation_runs_valid_state",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "application_id"],
            ["applications.organization_id", "applications.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "interview_session_id"],
            ["interview_sessions.organization_id", "interview_sessions.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "rubric_version_id"],
            ["rubric_versions.organization_id", "rubric_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "interview_plan_id"],
            ["interview_plan_runs.organization_id", "interview_plan_runs.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "interview_session_id", "version"),
    )
    op.create_index(
        "ix_evaluation_runs_organization_application",
        "evaluation_runs",
        ["organization_id", "application_id"],
    )
    op.create_index(
        "ix_evaluation_runs_status_created_at", "evaluation_runs", ["status", "created_at"]
    )
    op.execute("ALTER TABLE evaluation_runs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE evaluation_runs FORCE ROW LEVEL SECURITY")
    op.execute(
        """CREATE POLICY evaluation_runs_tenant_isolation ON evaluation_runs
        USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        )"""
    )
    op.execute(
        """CREATE FUNCTION prevent_evaluation_run_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'evaluation runs are immutable';
        END;
        $$ LANGUAGE plpgsql"""
    )
    op.execute(
        """CREATE TRIGGER evaluation_runs_immutable
        BEFORE UPDATE OR DELETE ON evaluation_runs
        FOR EACH ROW EXECUTE FUNCTION prevent_evaluation_run_mutation()"""
    )
    op.execute("GRANT SELECT, INSERT ON evaluation_runs TO ia_rh_app")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS evaluation_runs_immutable ON evaluation_runs")
    op.execute("DROP FUNCTION IF EXISTS prevent_evaluation_run_mutation()")
    op.execute("DROP POLICY IF EXISTS evaluation_runs_tenant_isolation ON evaluation_runs")
    op.drop_table("evaluation_runs")

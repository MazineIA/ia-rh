"""Add versioned rubric suggestion runs.

Revision ID: 20260830_0008
Revises: 20260830_0007
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260830_0008"
down_revision: str | None = "20260830_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rubric_suggestion_runs",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vacancy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(13), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.String(20), nullable=False),
        sa.Column("prompt_version", sa.String(60), nullable=False),
        sa.Column("provider", sa.String(60), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("suggestion_json", postgresql.JSONB(), nullable=True),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("accepted_rubric_id", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["organization_id", "vacancy_id"],
            ["vacancies.organization_id", "vacancies.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "accepted_rubric_id"],
            ["rubric_versions.organization_id", "rubric_versions.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
    )
    op.create_index(
        "ix_rubric_suggestion_runs_organization_id_vacancy_id",
        "rubric_suggestion_runs",
        ["organization_id", "vacancy_id"],
    )
    op.execute("ALTER TABLE rubric_suggestion_runs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE rubric_suggestion_runs FORCE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY rubric_suggestion_runs_tenant_isolation ON rubric_suggestion_runs
        USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        )""")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON rubric_suggestion_runs TO ia_rh_app")


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS rubric_suggestion_runs_tenant_isolation ON rubric_suggestion_runs"
    )
    op.drop_table("rubric_suggestion_runs")

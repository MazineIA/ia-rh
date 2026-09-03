"""Add versioned candidate profiles.

Revision ID: 20260830_0006
Revises: 20260829_0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260830_0006"
down_revision: str | None = "20260829_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "candidate_profiles",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.String(20), nullable=False),
        sa.Column("extractor_version", sa.String(40), nullable=False),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column("profile_json", postgresql.JSONB(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("status", sa.String(9), nullable=False),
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
            ["organization_id", "candidate_id"],
            ["candidates.organization_id", "candidates.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "document_id"],
            ["candidate_documents.organization_id", "candidate_documents.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "candidate_id", "version"),
    )
    op.create_index(
        "ix_candidate_profiles_organization_id_candidate_id",
        "candidate_profiles",
        ["organization_id", "candidate_id"],
    )
    op.execute("ALTER TABLE candidate_profiles ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE candidate_profiles FORCE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY candidate_profiles_tenant_isolation ON candidate_profiles
        USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        )""")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON candidate_profiles TO ia_rh_app")
    op.create_table(
        "profile_extraction_jobs",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("requested_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column("status", sa.String(9), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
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
            ["organization_id", "candidate_id"],
            ["candidates.organization_id", "candidates.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "document_id"],
            ["candidate_documents.organization_id", "candidate_documents.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "profile_id"],
            ["candidate_profiles.organization_id", "candidate_profiles.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
    )
    op.create_index(
        "ix_profile_extraction_jobs_status_created_at",
        "profile_extraction_jobs",
        ["status", "created_at"],
    )
    op.execute("ALTER TABLE profile_extraction_jobs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE profile_extraction_jobs FORCE ROW LEVEL SECURITY")
    op.execute("""CREATE POLICY profile_extraction_jobs_tenant_isolation ON profile_extraction_jobs
        USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        )""")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON profile_extraction_jobs TO ia_rh_app")


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS profile_extraction_jobs_tenant_isolation ON profile_extraction_jobs"
    )
    op.drop_table("profile_extraction_jobs")
    op.execute("DROP POLICY IF EXISTS candidate_profiles_tenant_isolation ON candidate_profiles")
    op.drop_table("candidate_profiles")

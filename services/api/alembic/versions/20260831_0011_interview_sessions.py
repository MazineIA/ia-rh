"""Add consent records and idempotent interview sessions.

Revision ID: 20260831_0011
Revises: 20260831_0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260831_0011"
down_revision: str | None = "20260831_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tenant_policy(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""CREATE POLICY {table}_tenant_isolation ON {table}
        USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        )"""
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO ia_rh_app")


def upgrade() -> None:
    op.create_table(
        "interview_consents",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invitation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("notice_version", sa.String(60), nullable=False),
        sa.Column("microphone_ready", sa.Boolean(), nullable=False),
        sa.Column("audio_output_ready", sa.Boolean(), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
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
            ["organization_id", "invitation_id"],
            ["invitations.organization_id", "invitations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "invitation_id", "notice_version"),
    )
    op.create_index(
        "ix_interview_consents_organization_invitation",
        "interview_consents",
        ["organization_id", "invitation_id"],
    )
    _tenant_policy("interview_consents")
    op.execute(
        """CREATE FUNCTION prevent_interview_consent_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'interview consents are immutable';
        END;
        $$ LANGUAGE plpgsql"""
    )
    op.execute(
        """CREATE TRIGGER interview_consents_immutable
        BEFORE UPDATE OR DELETE ON interview_consents
        FOR EACH ROW EXECUTE FUNCTION prevent_interview_consent_mutation()"""
    )

    op.create_table(
        "interview_sessions",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("application_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invitation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("consent_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("interview_plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("room_name", sa.String(120), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
            ["organization_id", "application_id"],
            ["applications.organization_id", "applications.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "invitation_id"],
            ["invitations.organization_id", "invitations.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "consent_id"],
            ["interview_consents.organization_id", "interview_consents.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "interview_plan_id"],
            ["interview_plan_runs.organization_id", "interview_plan_runs.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "invitation_id"),
        sa.UniqueConstraint("room_name"),
    )
    op.create_index(
        "ix_interview_sessions_organization_application",
        "interview_sessions",
        ["organization_id", "application_id"],
    )
    _tenant_policy("interview_sessions")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS interview_sessions_tenant_isolation ON interview_sessions")
    op.drop_table("interview_sessions")
    op.execute("DROP TRIGGER IF EXISTS interview_consents_immutable ON interview_consents")
    op.execute("DROP FUNCTION IF EXISTS prevent_interview_consent_mutation()")
    op.execute("DROP POLICY IF EXISTS interview_consents_tenant_isolation ON interview_consents")
    op.drop_table("interview_consents")

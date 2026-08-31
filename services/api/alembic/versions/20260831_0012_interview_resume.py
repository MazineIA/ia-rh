"""Add resumable interview session state.

Revision ID: 20260831_0012
Revises: 20260831_0011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260831_0012"
down_revision: str | None = "20260831_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("interview_sessions", sa.Column("last_heartbeat_at", sa.DateTime(timezone=True)))
    op.add_column("interview_sessions", sa.Column("disconnected_at", sa.DateTime(timezone=True)))
    op.create_table(
        "interview_resume_tokens",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("interview_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
            ["organization_id", "interview_session_id"],
            ["interview_sessions.organization_id", "interview_sessions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "ix_interview_resume_tokens_session",
        "interview_resume_tokens",
        ["organization_id", "interview_session_id"],
    )
    op.execute("ALTER TABLE interview_resume_tokens ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE interview_resume_tokens FORCE ROW LEVEL SECURITY")
    op.execute(
        """CREATE POLICY interview_resume_tokens_tenant_isolation ON interview_resume_tokens
        USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        )"""
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON interview_resume_tokens TO ia_rh_app")


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS interview_resume_tokens_tenant_isolation ON interview_resume_tokens"
    )
    op.drop_table("interview_resume_tokens")
    op.drop_column("interview_sessions", "disconnected_at")
    op.drop_column("interview_sessions", "last_heartbeat_at")

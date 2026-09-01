"""Add final interview turns and persisted checkpoints.

Revision ID: 20260831_0013
Revises: 20260831_0012
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260831_0013"
down_revision: str | None = "20260831_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "interview_sessions",
        sa.Column("elapsed_seconds", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "interview_sessions",
        sa.Column("interviewer_checkpoint", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "interview_sessions",
        sa.Column(
            "covered_question_ids",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.create_table(
        "interview_turns",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("interview_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", sa.String(120), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.String(9), nullable=False),
        sa.Column("text", sa.String(20_000), nullable=False),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column("question_id", sa.String(64), nullable=True),
        sa.Column("start_offset_ms", sa.Integer(), nullable=False),
        sa.Column("end_offset_ms", sa.Integer(), nullable=False),
        sa.Column("is_final", sa.Boolean(), nullable=False),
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
        sa.CheckConstraint("is_final", name="interview_turns_final_only"),
        sa.CheckConstraint("start_offset_ms >= 0", name="interview_turns_start_offset"),
        sa.CheckConstraint("end_offset_ms >= start_offset_ms", name="interview_turns_end_offset"),
        sa.ForeignKeyConstraint(
            ["organization_id", "interview_session_id"],
            ["interview_sessions.organization_id", "interview_sessions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "interview_session_id", "sequence"),
        sa.UniqueConstraint("organization_id", "interview_session_id", "event_id"),
    )
    op.create_index(
        "ix_interview_turns_organization_session",
        "interview_turns",
        ["organization_id", "interview_session_id"],
    )
    op.execute("ALTER TABLE interview_turns ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE interview_turns FORCE ROW LEVEL SECURITY")
    op.execute(
        """CREATE POLICY interview_turns_tenant_isolation ON interview_turns
        USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        )"""
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON interview_turns TO ia_rh_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS interview_turns_tenant_isolation ON interview_turns")
    op.drop_table("interview_turns")
    op.drop_column("interview_sessions", "covered_question_ids")
    op.drop_column("interview_sessions", "interviewer_checkpoint")
    op.drop_column("interview_sessions", "elapsed_seconds")

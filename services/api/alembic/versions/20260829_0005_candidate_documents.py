"""Add candidate document metadata.

Revision ID: 20260829_0005
Revises: 20260829_0004
Create Date: 2026-08-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260829_0005"
down_revision: str | None = "20260829_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "candidate_documents",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("declared_mime", sa.String(100), nullable=False),
        sa.Column("status", sa.String(14), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(64), nullable=True),
        sa.Column("detected_mime", sa.String(100), nullable=True),
        sa.Column("rejection_reason", sa.String(120), nullable=True),
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("uuidv7()"),
            nullable=False,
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "object_key"),
    )
    op.create_index(
        "ix_candidate_documents_organization_id_candidate_id",
        "candidate_documents",
        ["organization_id", "candidate_id"],
    )
    op.execute("ALTER TABLE candidate_documents ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE candidate_documents FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY candidate_documents_tenant_isolation ON candidate_documents
        USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
        )
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON candidate_documents TO ia_rh_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS candidate_documents_tenant_isolation ON candidate_documents")
    op.drop_table("candidate_documents")

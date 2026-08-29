"""Add candidates and applications.

Revision ID: 20260829_0004
Revises: 20260829_0003
Create Date: 2026-08-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260829_0004"
down_revision: str | None = "20260829_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _common_columns() -> list[sa.Column[object]]:
    return [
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
    ]


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_rubric_versions_organization_vacancy_id",
        "rubric_versions",
        ["organization_id", "vacancy_id", "id"],
    )
    op.create_table(
        "candidates",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("external_ref", sa.String(120), nullable=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("status", sa.String(8), nullable=False),
        *_common_columns(),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "external_ref"),
    )
    op.create_index(
        "ix_candidates_organization_id_status", "candidates", ["organization_id", "status"]
    )
    op.create_table(
        "applications",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vacancy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rubric_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(21), nullable=False),
        *_common_columns(),
        sa.ForeignKeyConstraint(
            ["organization_id", "candidate_id"],
            ["candidates.organization_id", "candidates.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "vacancy_id"],
            ["vacancies.organization_id", "vacancies.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "vacancy_id", "rubric_version_id"],
            [
                "rubric_versions.organization_id",
                "rubric_versions.vacancy_id",
                "rubric_versions.id",
            ],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
    )
    op.create_index(
        "ix_applications_organization_id_vacancy_id",
        "applications",
        ["organization_id", "vacancy_id"],
    )
    op.create_index(
        "ix_applications_organization_id_candidate_id",
        "applications",
        ["organization_id", "candidate_id"],
    )
    op.create_index(
        "uq_applications_active_candidate_vacancy",
        "applications",
        ["organization_id", "candidate_id", "vacancy_id"],
        unique=True,
        postgresql_where=sa.text("status NOT IN ('REJECTED', 'WITHDRAWN')"),
    )

    for table in ("candidates", "applications"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
            WITH CHECK (
                organization_id = nullif(current_setting('app.organization_id', true), '')::uuid
            )
            """
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO ia_rh_app")


def downgrade() -> None:
    for table in ("applications", "candidates"):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
    op.drop_table("applications")
    op.drop_table("candidates")
    op.drop_constraint(
        "uq_rubric_versions_organization_vacancy_id", "rubric_versions", type_="unique"
    )

"""Add vacancies and immutable rubric versions.

Revision ID: 20260829_0003
Revises: 20260829_0002
Create Date: 2026-08-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260829_0003"
down_revision: str | None = "20260829_0002"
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
    op.create_table(
        "vacancies",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column("status", sa.String(9), nullable=False),
        *_common_columns(),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
    )
    op.create_index(
        "ix_vacancies_organization_id_status", "vacancies", ["organization_id", "status"]
    )
    op.create_table(
        "rubric_versions",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vacancy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(9), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        *_common_columns(),
        sa.ForeignKeyConstraint(
            ["organization_id", "vacancy_id"],
            ["vacancies.organization_id", "vacancies.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "vacancy_id", "version"),
    )
    op.create_index(
        "ix_rubric_versions_organization_id_vacancy_id",
        "rubric_versions",
        ["organization_id", "vacancy_id"],
    )
    op.create_table(
        "competencies",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rubric_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("weight", sa.Integer(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("expected_evidence", postgresql.JSONB(), nullable=False),
        sa.Column("anchors", postgresql.JSONB(), nullable=False),
        *_common_columns(),
        sa.CheckConstraint("weight >= 1 AND weight <= 100", name="ck_competencies_weight_range"),
        sa.ForeignKeyConstraint(
            ["organization_id", "rubric_version_id"],
            ["rubric_versions.organization_id", "rubric_versions.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "rubric_version_id", "name"),
    )
    op.create_index(
        "ix_competencies_organization_id_rubric_version_id",
        "competencies",
        ["organization_id", "rubric_version_id"],
    )

    for table in ("vacancies", "rubric_versions", "competencies"):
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

    op.execute(
        """
        CREATE FUNCTION prevent_published_rubric_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF lower(OLD.status) = 'published' THEN
                RAISE EXCEPTION 'published rubric versions are immutable';
            END IF;
            RETURN NEW;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER rubric_versions_immutable
        BEFORE UPDATE OR DELETE ON rubric_versions
        FOR EACH ROW EXECUTE FUNCTION prevent_published_rubric_mutation()
        """
    )
    op.execute(
        """
        CREATE FUNCTION prevent_published_competency_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE parent_status text;
        BEGIN
            SELECT status INTO parent_status FROM rubric_versions
            WHERE id = OLD.rubric_version_id AND organization_id = OLD.organization_id;
            IF lower(parent_status) = 'published' THEN
                RAISE EXCEPTION 'competencies in published rubrics are immutable';
            END IF;
            RETURN NEW;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER competencies_immutable
        BEFORE UPDATE OR DELETE ON competencies
        FOR EACH ROW EXECUTE FUNCTION prevent_published_competency_mutation()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS competencies_immutable ON competencies")
    op.execute("DROP FUNCTION IF EXISTS prevent_published_competency_mutation")
    op.execute("DROP TRIGGER IF EXISTS rubric_versions_immutable ON rubric_versions")
    op.execute("DROP FUNCTION IF EXISTS prevent_published_rubric_mutation")
    for table in ("competencies", "rubric_versions", "vacancies"):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
    op.drop_table("competencies")
    op.drop_table("rubric_versions")
    op.drop_table("vacancies")

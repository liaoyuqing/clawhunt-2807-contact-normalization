"""crm_company and crm_contact with the one-primary-per-company index.

Revision ID: 0001_crm_contact
Revises:
Create Date: 2026-12-06
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_crm_contact"
down_revision = None
branch_labels = None
depends_on = None

PRIMARY_WHERE = "member_identity = 'primary' AND deleted_at IS NULL"


def _uuid_type() -> sa.types.TypeEngine:
    return sa.Uuid(as_uuid=True)


def upgrade() -> None:
    # This slice adds two plain tables and two indexes; neither carries a
    # vector column. pgvector belongs to the platform baseline and is managed
    # by whoever provisions the database, so the migration must not create the
    # extension: CREATE EXTENSION needs SUPERUSER/CREATEDB and would fail (or
    # drift) on a least-privilege application role.
    op.create_table(
        "crm_company",
        sa.Column("id", _uuid_type(), primary_key=True),
        sa.Column("org_id", _uuid_type(), nullable=False),
        sa.Column("site_id", _uuid_type(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_crm_company_org_id", "crm_company", ["org_id"])
    op.create_index("ix_crm_company_site_id", "crm_company", ["site_id"])

    op.create_table(
        "crm_contact",
        sa.Column("id", _uuid_type(), primary_key=True),
        sa.Column("org_id", _uuid_type(), nullable=False),
        sa.Column("site_id", _uuid_type(), nullable=False),
        sa.Column("company_id", _uuid_type(), sa.ForeignKey("crm_company.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("mobile", sa.String(20), nullable=True),
        sa.Column("email", sa.String(120), nullable=True),
        sa.Column("title", sa.String(120), nullable=True),
        sa.Column("member_identity", sa.String(16), nullable=False, server_default="customer"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("member_identity IN ('primary', 'staff', 'customer')", name="ck_crm_contact_identity"),
    )
    op.create_index("ix_crm_contact_org_id", "crm_contact", ["org_id"])
    op.create_index("ix_crm_contact_site_id", "crm_contact", ["site_id"])
    op.create_index("ix_crm_contact_mobile", "crm_contact", ["mobile"])
    op.create_index("ix_crm_contact_email", "crm_contact", ["email"])
    op.create_index(
        "uq_crm_contact_primary_per_company",
        "crm_contact",
        ["company_id"],
        unique=True,
        postgresql_where=sa.text(PRIMARY_WHERE),
        sqlite_where=sa.text(PRIMARY_WHERE),
    )


def downgrade() -> None:
    op.drop_index("uq_crm_contact_primary_per_company", table_name="crm_contact")
    op.drop_index("ix_crm_contact_email", table_name="crm_contact")
    op.drop_index("ix_crm_contact_mobile", table_name="crm_contact")
    op.drop_index("ix_crm_contact_site_id", table_name="crm_contact")
    op.drop_index("ix_crm_contact_org_id", table_name="crm_contact")
    op.drop_table("crm_contact")
    op.drop_index("ix_crm_company_site_id", table_name="crm_company")
    op.drop_index("ix_crm_company_org_id", table_name="crm_company")
    op.drop_table("crm_company")
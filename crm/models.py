"""SQLAlchemy 2.0 models for the CRM core objects in this slice."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Native UUID on PostgreSQL 16, CHAR(32) on SQLite; as_uuid keeps Python
# values as uuid.UUID on both dialects.
UUIDType = Uuid(as_uuid=True)

PRIMARY_UNIQUE_WHERE = text(
    "member_identity = 'primary' AND deleted_at IS NULL"
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Company(Base):
    """A member company inside the member-space platform."""

    __tablename__ = "crm_company"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    contacts: Mapped[list["Contact"]] = relationship(back_populates="company")


class Contact(Base):
    """A CRM contact.

    Business tables carry id / org_id / site_id / created_at / created_by /
    updated_at / deleted_at (soft delete) as required by the platform
    convention. member_identity is one of primary / staff / customer; a
    partial unique index guarantees at most one primary per company.
    """

    __tablename__ = "crm_contact"
    __table_args__ = (
        Index(
            "uq_crm_contact_primary_per_company",
            "company_id",
            unique=True,
            postgresql_where=PRIMARY_UNIQUE_WHERE,
            sqlite_where=PRIMARY_UNIQUE_WHERE,
        ),
        Index("ix_crm_contact_mobile", "mobile"),
        Index("ix_crm_contact_email", "email"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False, index=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("crm_company.id", ondelete="RESTRICT"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    mobile: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    member_identity: Mapped[str] = mapped_column(String(16), default="customer", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    company: Mapped[Company | None] = relationship(back_populates="contacts")


__all__ = ["Base", "Company", "Contact", "utcnow"]

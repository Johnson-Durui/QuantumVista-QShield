"""SQLAlchemy 2.0 ORM models for KMS, CBOM Scans, PKI, and Audit Chain."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for QShield ORM entities."""


class ManagedKey(Base):
    """Persistent enterprise PQC key managed by QShield KMS."""

    __tablename__ = "kms_keys"

    key_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    alias: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    purpose: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE", nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    nist_level: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    versions: Mapped[list["KeyVersion"]] = relationship(
        back_populates="key",
        cascade="all, delete-orphan",
        order_by="KeyVersion.version",
    )


class KeyVersion(Base):
    """Immutable versioned key material retained across key rotations."""

    __tablename__ = "kms_key_versions"
    __table_args__ = (UniqueConstraint("key_id", "version", name="uq_key_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key_id: Mapped[str] = mapped_column(ForeignKey("kms_keys.key_id", ondelete="CASCADE"), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE", nullable=False)
    public_key_b64: Mapped[str] = mapped_column(Text, nullable=False)
    secret_key_b64: Mapped[str] = mapped_column(Text, nullable=False)
    pk_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sk_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    fingerprint_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    key: Mapped[ManagedKey] = relationship(back_populates="versions")


class AuditLogEntry(Base):
    """Tamper-evident SHA-256 hash-chained security audit entry."""

    __tablename__ = "kms_audit_log"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entry_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    timestamp: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    detail_zh: Mapped[str] = mapped_column(Text, nullable=False)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class ScanRecord(Base):
    """Persisted CBOM cryptographic asset scan report."""

    __tablename__ = "cbom_scans"

    scan_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target: Mapped[str] = mapped_column(String(256), nullable=False)
    files_scanned: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    lines_scanned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    elapsed_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    hndl_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    critical_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    high_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    medium_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    safe_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    findings_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class PkiCertificate(Base):
    """Persisted 3-tier PQC PKI certificate (Root CA / Intermediate CA / Leaf)."""

    __tablename__ = "pki_certificates"

    cert_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    serial_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    tier: Mapped[str] = mapped_column(String(32), nullable=False)
    common_name: Mapped[str] = mapped_column(String(128), nullable=False)
    organization: Mapped[str] = mapped_column(String(128), nullable=False)
    sans_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    issuer_cert_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    issuer_cn: Mapped[str] = mapped_column(String(128), nullable=False)
    key_algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="VALID", nullable=False)
    not_before: Mapped[str] = mapped_column(String(64), nullable=False)
    not_after: Mapped[str] = mapped_column(String(64), nullable=False)
    validity_days: Mapped[int] = mapped_column(Integer, default=365, nullable=False)
    public_key_b64: Mapped[str] = mapped_column(Text, nullable=False)
    secret_key_b64: Mapped[str] = mapped_column(Text, nullable=False)
    tbs_json: Mapped[str] = mapped_column(Text, nullable=False)
    signature_b64: Mapped[str] = mapped_column(Text, nullable=False)
    public_key_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    signature_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    fingerprint_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    pem_block: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoke_reason: Mapped[str] = mapped_column(String(64), default="", nullable=False)

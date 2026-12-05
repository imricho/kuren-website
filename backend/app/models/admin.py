"""Platform admin: role grants, audit trail and privacy-conscious instrumentation.

None of these tables stores guest data (names, contacts, messages, `?to=` values), IP
addresses or user agents. See docs/admin/README.md for counting rules and retention.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.admin_roles import ROLES
from app.db.base import Base

PAGE_SURFACES = ("home", "gallery", "template_preview", "invitation")
TRAFFIC_SOURCES = ("direct", "search", "social", "messaging", "internal", "other")
PRODUCT_EVENTS = ("account_registered", "invitation_created", "template_selected", "invitation_published")
ROUTE_GROUPS = ("rsvp_submit", "publish", "upload", "public_invitation", "api_other")
OPS_RECORD_KINDS = ("backup", "restore_test")
OPS_RECORD_STATUSES = ("success", "failure")
#: Upper bounds (ms) of the request latency histogram; the last bucket is "> 2500".
LATENCY_BOUNDS_MS = (100, 250, 500, 1000, 2500)


def _in_list(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class AdminRoleGrant(Base):
    """One platform-admin role held by one account. No row = not an admin."""

    __tablename__ = "admin_role_grants"
    __table_args__ = (
        UniqueConstraint("user_id", "role", name="uq_admin_role_grants_user_id_role"),
        CheckConstraint(_in_list("role", ROLES), name="role"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    #: NULL when granted from the command line (provisioning).
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AdminAuditEvent(Base):
    """Append-only record of sensitive admin actions. `details` holds ids and enum values only."""

    __tablename__ = "admin_audit_events"
    __table_args__ = (Index("ix_admin_audit_events_occurred_at", text("occurred_at DESC")),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    #: The admin who acted (NULL for the command line, or if that account was deleted).
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    #: "admin" (via the API) or "cli".
    actor_label: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )


class InstrumentationMarker(Base):
    """When a kind of measurement started. Periods before `started_at` are reported unavailable."""

    __tablename__ = "instrumentation_markers"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ProductEvent(Base):
    """Product-journey events (registration, creation, template choice, publish).

    `properties` only holds registry enum values (category, variant, theme id).
    """

    __tablename__ = "product_events"
    __table_args__ = (
        CheckConstraint(_in_list("event", PRODUCT_EVENTS), name="event"),
        Index("ix_product_events_event_occurred_at", "event", "occurred_at"),
        Index("ix_product_events_user_id_event", "user_id", "event"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    event: Mapped[str] = mapped_column(String(40), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    invitation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("invitations.id", ondelete="SET NULL"), nullable=True
    )
    properties: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )


class PageViewCount(Base):
    """Hourly page-view counters (UTC hour). `path_key` is '' or the invitation id."""

    __tablename__ = "page_view_counts"
    __table_args__ = (
        CheckConstraint(_in_list("surface", PAGE_SURFACES), name="surface"),
        CheckConstraint(_in_list("source", TRAFFIC_SOURCES), name="source"),
        Index("ix_page_view_counts_bucket_start", "bucket_start"),
    )

    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    surface: Mapped[str] = mapped_column(String(20), primary_key=True)
    path_key: Mapped[str] = mapped_column(String(36), primary_key=True)
    source: Mapped[str] = mapped_column(String(16), primary_key=True)
    views: Mapped[int] = mapped_column(Integer, nullable=False)


class RequestMetricHourly(Base):
    """The API's own request counts and latency histogram per route group and UTC hour."""

    __tablename__ = "request_metrics_hourly"
    __table_args__ = (CheckConstraint(_in_list("route_group", ROUTE_GROUPS), name="route_group"),)

    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    route_group: Mapped[str] = mapped_column(String(24), primary_key=True)
    requests: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    client_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    server_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms_sum: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    le_100: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    le_250: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    le_500: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    le_1000: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    le_2500: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gt_2500: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class OpsRecord(Base):
    """A backup or restore-test outcome reported by an operations script (`app.cli ops record`)."""

    __tablename__ = "ops_records"
    __table_args__ = (
        CheckConstraint(_in_list("kind", OPS_RECORD_KINDS), name="kind"),
        CheckConstraint(_in_list("status", OPS_RECORD_STATUSES), name="status"),
        Index("ix_ops_records_kind_recorded_at", "kind", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    #: When the backup/restore test finished (reported by the script).
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)


class AdminMfa(Base):
    """An admin's TOTP enrolment. The secret is Fernet-encrypted (MFA_ENCRYPTION_KEY)."""

    __tablename__ = "admin_mfa"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    #: The confirmed secret (NULL until enrolment is confirmed).
    secret_encrypted: Mapped[str | None] = mapped_column(String(255), nullable=True)
    #: A secret shown during set-up and not yet confirmed with a code.
    pending_secret_encrypted: Mapped[str | None] = mapped_column(String(255), nullable=True)
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: The last accepted 30-second step: a code is never accepted twice.
    last_used_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AdminRecoveryCode(Base):
    """A one-time recovery code (argon2 hash only)."""

    __tablename__ = "admin_recovery_codes"
    __table_args__ = (Index("ix_admin_recovery_codes_user_id", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

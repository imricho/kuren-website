"""Platform admin: role grants, audit trail, instrumentation

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-05

Additive only; no existing row changes.

- `admin_role_grants`: platform-admin roles per account (no row = not an admin). Nobody is
  granted anything here: the first super admin is provisioned with `python -m app.cli admin grant`.
- `admin_audit_events`: append-only record of sensitive admin actions (ids and enum values only).
- `instrumentation_markers`: when each measurement started (rows inserted below = now), so
  periods before that are reported as unavailable instead of zero.
- `product_events`: registration / invitation created / template selected / published.
- `page_view_counts`: hourly aggregated page views (no IPs, user agents or query strings).
- `request_metrics_hourly`: the API's own request counts and latency histogram per route group.
- `ops_records`: backup and restore-test outcomes reported by operations scripts.

DOWNGRADE drops these tables (all admin roles, the audit trail and collected metrics are lost).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = ("super_admin", "support", "content", "operations")
PAGE_SURFACES = ("home", "gallery", "template_preview", "invitation")
TRAFFIC_SOURCES = ("direct", "search", "social", "messaging", "internal", "other")
PRODUCT_EVENTS = ("account_registered", "invitation_created", "template_selected", "invitation_published")
ROUTE_GROUPS = ("rsvp_submit", "publish", "upload", "public_invitation", "api_other")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"




def upgrade() -> None:
    op.create_table(
        "admin_role_grants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE", name=op.f("fk_admin_role_grants_user_id_users")), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("granted_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL", name=op.f("fk_admin_role_grants_granted_by_users")), nullable=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_role_grants")),
        sa.UniqueConstraint("user_id", "role", name="uq_admin_role_grants_user_id_role"),
        sa.CheckConstraint(_in("role", ROLES), name=op.f("ck_admin_role_grants_role")),
    )
    op.create_table(
        "admin_audit_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL", name=op.f("fk_admin_audit_events_actor_user_id_users")), nullable=True),
        sa.Column("actor_label", sa.String(32), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=False),
        sa.Column("target_id", sa.String(64), nullable=True),
        sa.Column("details", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_audit_events")),
    )
    op.create_index("ix_admin_audit_events_occurred_at", "admin_audit_events", [sa.text("occurred_at DESC")])
    op.create_table(
        "instrumentation_markers",
        sa.Column("key", sa.String(40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_instrumentation_markers")),
    )
    op.create_table(
        "product_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("event", sa.String(40), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL", name=op.f("fk_product_events_user_id_users")), nullable=True),
        sa.Column("invitation_id", sa.Uuid(), sa.ForeignKey("invitations.id", ondelete="SET NULL", name=op.f("fk_product_events_invitation_id_invitations")), nullable=True),
        sa.Column("properties", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_events")),
        sa.CheckConstraint(_in("event", PRODUCT_EVENTS), name=op.f("ck_product_events_event")),
    )
    op.create_index("ix_product_events_event_occurred_at", "product_events", ["event", "occurred_at"])
    op.create_index("ix_product_events_user_id_event", "product_events", ["user_id", "event"])
    op.create_table(
        "page_view_counts",
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("surface", sa.String(20), nullable=False),
        sa.Column("path_key", sa.String(36), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("views", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("bucket_start", "surface", "path_key", "source", name=op.f("pk_page_view_counts")),
        sa.CheckConstraint(_in("surface", PAGE_SURFACES), name=op.f("ck_page_view_counts_surface")),
        sa.CheckConstraint(_in("source", TRAFFIC_SOURCES), name=op.f("ck_page_view_counts_source")),
    )
    op.create_index("ix_page_view_counts_bucket_start", "page_view_counts", ["bucket_start"])
    op.create_table(
        "request_metrics_hourly",
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("route_group", sa.String(24), nullable=False),
        *[sa.Column(name, sa.Integer(), nullable=False) for name in ("requests", "client_errors", "server_errors")],
        sa.Column("duration_ms_sum", sa.BigInteger(), nullable=False),
        *[sa.Column(name, sa.Integer(), nullable=False) for name in ("le_100", "le_250", "le_500", "le_1000", "le_2500", "gt_2500")],
        sa.PrimaryKeyConstraint("bucket_start", "route_group", name=op.f("pk_request_metrics_hourly")),
        sa.CheckConstraint(_in("route_group", ROUTE_GROUPS), name=op.f("ck_request_metrics_hourly_route_group")),
    )
    op.create_table(
        "ops_records",
        sa.Column("id", sa.BigInteger(), autoincrement=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("note", sa.String(200), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ops_records")),
        sa.CheckConstraint(_in("kind", ("backup", "restore_test")), name=op.f("ck_ops_records_kind")),
        sa.CheckConstraint(_in("status", ("success", "failure")), name=op.f("ck_ops_records_status")),
    )
    op.create_index("ix_ops_records_kind_recorded_at", "ops_records", ["kind", "recorded_at"])
    # Measurement starts now: earlier periods are reported unavailable, never reconstructed.
    op.execute(
        "INSERT INTO instrumentation_markers (key, started_at) VALUES "
        "('product_events', now()), ('page_views', now()), ('request_metrics', now())"
    )


def downgrade() -> None:
    op.drop_index("ix_ops_records_kind_recorded_at", table_name="ops_records")
    op.drop_table("ops_records")
    op.drop_table("request_metrics_hourly")
    op.drop_index("ix_page_view_counts_bucket_start", table_name="page_view_counts")
    op.drop_table("page_view_counts")
    op.drop_index("ix_product_events_user_id_event", table_name="product_events")
    op.drop_index("ix_product_events_event_occurred_at", table_name="product_events")
    op.drop_table("product_events")
    op.drop_table("instrumentation_markers")
    op.drop_index("ix_admin_audit_events_occurred_at", table_name="admin_audit_events")
    op.drop_table("admin_audit_events")
    op.drop_table("admin_role_grants")

"""Operations status from real measurements only.

- database: a live query plus pg_database_size (capacity only if DATABASE_CAPACITY_BYTES is set);
- media: bytes of stored uploads (DB) and the media volume's usage (statvfs);
- request groups: the API's own measurements (app/core/request_metrics.py);
- backups / restore tests: only what operations scripts reported with `app.cli ops record`.
Anything without a source is `not_monitored`; nothing is inferred from configuration.
"""

import shutil
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import InvitationAsset, OpsRecord, RequestMetricHourly
from app.models.admin import LATENCY_BOUNDS_MS, ROUTE_GROUPS
from app.services.admin_metrics_service import marker

#: A backup older than this (or a failed latest one) needs attention.
BACKUP_MAX_AGE = timedelta(hours=48)
#: A restore test older than this needs attention.
RESTORE_TEST_MAX_AGE = timedelta(days=90)
_BUCKETS = ("le_100", "le_250", "le_500", "le_1000", "le_2500", "gt_2500")


def _database(db: Session, settings: Settings) -> dict[str, Any]:
    try:
        size = db.scalar(text("SELECT pg_database_size(current_database())"))
        return {"status": "ok", "size_bytes": int(size), "capacity_bytes": settings.database_capacity_bytes}
    except Exception:
        db.rollback()
        return {"status": "unavailable", "size_bytes": None, "capacity_bytes": settings.database_capacity_bytes}


def _media(db: Session, settings: Settings) -> dict[str, Any]:
    asset_bytes = db.scalar(select(func.coalesce(func.sum(InvitationAsset.bytes), 0)))
    try:
        usage = shutil.disk_usage(settings.media_root)
        used, total = usage.used, usage.total
    except OSError:
        used = total = None
    return {"asset_bytes": int(asset_bytes or 0), "volume_used_bytes": used, "volume_total_bytes": total}


def _p95_bound(row: Any) -> tuple[int | None, bool]:
    requests = int(row.requests or 0)
    if not requests:
        return None, False
    target = 0.95 * requests
    running = 0
    for bound, name in zip((*LATENCY_BOUNDS_MS, None), _BUCKETS, strict=True):
        running += int(getattr(row, name) or 0)
        if running >= target:
            return (bound if bound is not None else LATENCY_BOUNDS_MS[-1]), bound is None
    return LATENCY_BOUNDS_MS[-1], True


def request_groups(db: Session, now: datetime, window_hours: int) -> list[dict[str, Any]]:
    since = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=window_hours - 1)
    cols = [func.coalesce(func.sum(getattr(RequestMetricHourly, c)), 0).label(c)
            for c in ("requests", "client_errors", "server_errors", *_BUCKETS)]
    rows = {
        r.route_group: r
        for r in db.execute(
            select(RequestMetricHourly.route_group, *cols)
            .where(RequestMetricHourly.bucket_start >= since)
            .group_by(RequestMetricHourly.route_group)
        ).all()
    }
    out = []
    for group in ROUTE_GROUPS:
        r = rows.get(group)
        p95, over = _p95_bound(r) if r is not None else (None, False)
        out.append({
            "key": group, "window_hours": window_hours,
            "requests": int(r.requests) if r is not None else 0,
            "client_errors": int(r.client_errors) if r is not None else 0,
            "server_errors": int(r.server_errors) if r is not None else 0,
            "p95_ms_upper_bound": p95, "p95_over_max": over,
        })
    return out


def _record_status(db: Session, kind: str, max_age: timedelta, now: datetime) -> dict[str, Any]:
    last_success = db.scalar(select(func.max(OpsRecord.recorded_at)).where(OpsRecord.kind == kind, OpsRecord.status == "success"))
    last_failure = db.scalar(select(func.max(OpsRecord.recorded_at)).where(OpsRecord.kind == kind, OpsRecord.status == "failure"))
    if last_success is None and last_failure is None:
        status = "not_monitored"
    elif last_success is None or (last_failure is not None and last_failure > last_success):
        status = "failed"
    elif now - last_success > max_age:
        status = "stale"
    else:
        status = "ok"
    return {"status": status, "last_success_at": last_success, "last_failure_at": last_failure}


def _links(settings: Settings) -> list[dict[str, str]]:
    out = []
    for item in settings.admin_ops_links:
        label, _, url = item.partition("=")
        if label.strip() and url.strip().startswith("https://"):
            out.append({"key": label.strip()[:40], "url": url.strip()})
    return out


def operations(db: Session, settings: Settings, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    metrics_since = marker(db, "request_metrics") if settings.request_metrics_enabled else None
    groups = (request_groups(db, now, 24) + request_groups(db, now, 168)) if metrics_since else []
    return {
        "generated_at": now,
        "database": _database(db, settings),
        "media": _media(db, settings),
        "request_metrics_since": metrics_since,
        "groups": groups,
        "availability": {"status": "not_monitored"},
        "backup": _record_status(db, "backup", BACKUP_MAX_AGE, now),
        "restore_test": _record_status(db, "restore_test", RESTORE_TEST_MAX_AGE, now),
        "links": _links(settings),
    }


def needs_attention(ops: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = [{
        "key": "database", "severity": "ok" if ops["database"]["status"] == "ok" else "issue",
        "value": None, "window_hours": None,
    }]
    day = {g["key"]: g for g in ops["groups"] if g["window_hours"] == 24}
    for group in ("rsvp_submit", "publish", "upload", "public_invitation"):
        key = f"{group}_server_errors"
        if not ops["request_metrics_since"]:
            items.append({"key": key, "severity": "unmonitored", "value": None, "window_hours": 24})
            continue
        errors = day.get(group, {}).get("server_errors", 0)
        items.append({"key": key, "severity": "issue" if errors else "ok", "value": errors, "window_hours": 24})
    items.append({"key": "availability", "severity": "unmonitored", "value": None, "window_hours": None})
    for kind in ("backup", "restore_test"):
        status = ops[kind]["status"]
        severity = {"ok": "ok", "not_monitored": "unmonitored"}.get(status, "issue")
        items.append({"key": kind, "severity": severity, "value": None, "window_hours": None})
    order = {"issue": 0, "unmonitored": 1, "ok": 2}
    return sorted(items, key=lambda i: order[i["severity"]])


def record(db: Session, *, kind: str, status: str, recorded_at: datetime, note: str | None) -> OpsRecord:
    row = OpsRecord(kind=kind, status=status, recorded_at=recorded_at, note=(note or None) and note[:200])
    db.add(row)
    db.commit()
    return row

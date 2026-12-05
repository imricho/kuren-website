"""Aggregate platform metrics for the admin dashboard.

Rules (see docs/admin/README.md "Metric definitions"):
- Period totals use [start of `from`, start of the day after `to`) in the requested time zone.
- Anything that depends on instrumentation (product events, page views) is `unavailable`
  with reason `not_tracked_before` when the period starts before tracking did. Earlier
  history is never reconstructed, and an unavailable value is never reported as 0.
- Only counts are returned: no guest names, contacts, messages or answers.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from sqlalchemy import Date, case, cast, func, literal, select
from sqlalchemy.orm import Session

from app.core import invitation_registry as registry
from app.core.errors import AppError
from app.core.themes import SELECTABLE_THEME_IDS
from app.models import (
    InstrumentationMarker,
    Invitation,
    InvitationPublication,
    InvitationRsvpResponse,
    PageViewCount,
    ProductEvent,
    User,
)
from app.models.admin import TRAFFIC_SOURCES

DEFAULT_TZ = "Asia/Jakarta"
MAX_PERIOD_DAYS = 366
COHORT_WINDOW_DAYS = 30
WEBSITE_SURFACES = ("home", "gallery", "template_preview")


class PeriodError(AppError):
    status_code = 422
    code = "validation_error"


@dataclass(frozen=True)
class Period:
    from_date: date
    to_date: date
    timezone: str
    start_utc: datetime
    end_utc: datetime

    def out(self) -> dict[str, Any]:
        return {
            "from": self.from_date.isoformat(), "to": self.to_date.isoformat(), "timezone": self.timezone,
            "start_utc": self.start_utc, "end_utc": self.end_utc,
        }

    def days(self) -> list[date]:
        return [self.from_date + timedelta(days=i) for i in range((self.to_date - self.from_date).days + 1)]


MIN_DATE = date(2000, 1, 1)


@lru_cache(maxsize=1)
def _known_zones() -> frozenset[str]:
    # IANA names only: aliases such as "localtime" resolve in Python but not in Postgres.
    return frozenset(
        z for z in available_timezones()
        if z not in ("localtime", "posixrules", "Factory") and not z.startswith(("posix/", "right/"))
    )


def _zone(tz: str | None) -> ZoneInfo:
    if (tz or DEFAULT_TZ) not in _known_zones():
        raise PeriodError("Unknown time zone.")
    try:
        return ZoneInfo(tz or DEFAULT_TZ)
    except (ZoneInfoNotFoundError, ValueError):
        raise PeriodError("Unknown time zone.") from None


def _day_start(day: date, zone: ZoneInfo) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=zone).astimezone(UTC)


def make_period(
    from_date: date | None, to_date: date | None, tz: str | None, *, now: datetime | None = None,
    default_days: int = 30,
) -> Period:
    zone = _zone(tz)
    today = (now or datetime.now(UTC)).astimezone(zone).date()
    to_date = to_date or today
    if to_date < MIN_DATE + timedelta(days=default_days):
        raise PeriodError("Dates before 2000 are not supported.")
    from_date = from_date or (to_date - timedelta(days=default_days - 1))
    if from_date < MIN_DATE or to_date < MIN_DATE:
        raise PeriodError("Dates before 2000 are not supported.")
    if from_date > to_date:
        raise PeriodError("The start date must be on or before the end date.")
    if (to_date - from_date).days + 1 > MAX_PERIOD_DAYS:
        raise PeriodError(f"Choose a period of at most {MAX_PERIOD_DAYS} days.")
    if to_date > today + timedelta(days=1):
        raise PeriodError("The period cannot end in the future.")
    return Period(from_date, to_date, zone.key, _day_start(from_date, zone), _day_start(to_date + timedelta(days=1), zone))


def metric(
    key: str, kind: str, unit: str, value: float | int | None, *,
    status: str = "ok", reason: str | None = None, since: datetime | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {"key": key, "kind": kind, "unit": unit, "status": status, "value": value}
    if reason:
        out["reason"] = reason
    if since is not None:
        out["since"] = since
    return out


def unavailable(key: str, kind: str, unit: str, reason: str, since: datetime | None = None) -> dict[str, Any]:
    return metric(key, kind, unit, None, status="unavailable", reason=reason, since=since)


def marker(db: Session, key: str) -> datetime | None:
    return db.scalar(select(InstrumentationMarker.started_at).where(InstrumentationMarker.key == key))


def covered(period_start_day: date, since: datetime | None, timezone: str) -> bool:
    """Whether tracking covers a range starting on `period_start_day` (local date).

    Tracking that began during the first day counts as covering it (`since` tells the UI
    the exact start); any earlier day is not covered.
    """
    if since is None:
        return False
    return period_start_day >= since.astimezone(ZoneInfo(timezone)).date()


def _tracking_gate(key: str, kind: str, unit: str, period: Period, since: datetime | None) -> dict[str, Any] | None:
    if since is None:
        return unavailable(key, kind, unit, "not_tracked")
    if not covered(period.from_date, since, period.timezone):
        return unavailable(key, kind, unit, "not_tracked_before", since)
    return None


def _in_period(column: Any, period: Period) -> Any:
    return (column >= period.start_utc) & (column < period.end_utc)


def _count(db: Session, model: Any, *where: Any) -> int:
    return int(db.scalar(select(func.count()).select_from(model).where(*where)) or 0)


# --- Shared metrics -----------------------------------------------------------------------


def new_accounts(db: Session, period: Period) -> dict[str, Any]:
    # Accounts are never deleted by the product, so the users table is the complete record.
    return metric("new_accounts", "period", "accounts", _count(db, User, _in_period(User.created_at, period)))


def published_now(db: Session) -> dict[str, Any]:
    return metric("published_now", "snapshot", "invitations", _count(db, Invitation, Invitation.status == "published"))


def rsvp_responses(db: Session, period: Period) -> dict[str, Any]:
    value = _count(db, InvitationRsvpResponse, _in_period(InvitationRsvpResponse.created_at, period))
    return metric("rsvp_responses", "period", "responses", value)


def _first_publish_per_user(since: datetime) -> Any:
    """Subquery: each tracked user's first publish (users registered since tracking began)."""
    return (
        select(ProductEvent.user_id.label("user_id"), func.min(ProductEvent.occurred_at).label("first_at"))
        .join(User, User.id == ProductEvent.user_id)
        .where(ProductEvent.event == "invitation_published", User.created_at >= since)
        .group_by(ProductEvent.user_id)
        .subquery()
    )


def first_time_publishers(db: Session, period: Period) -> dict[str, Any]:
    since = marker(db, "product_events")
    gate = _tracking_gate("first_time_publishers", "period", "users", period, since)
    if gate:
        return gate
    assert since is not None
    firsts = _first_publish_per_user(since)
    value = db.scalar(select(func.count()).select_from(firsts).where(_in_period(firsts.c.first_at, period))) or 0
    return metric("first_time_publishers", "period", "users", int(value), since=since)


def _page_views(db: Session, period: Period, surfaces: tuple[str, ...]) -> int:
    return int(db.scalar(
        select(func.coalesce(func.sum(PageViewCount.views), 0)).where(
            PageViewCount.surface.in_(surfaces), _in_period(PageViewCount.bucket_start, period)
        )
    ) or 0)


def page_view_metric(db: Session, period: Period, key: str, surfaces: tuple[str, ...]) -> dict[str, Any]:
    since = marker(db, "page_views")
    gate = _tracking_gate(key, "period", "views", period, since)
    if gate:
        return gate
    return metric(key, "period", "views", _page_views(db, period, surfaces), since=since)


def _breakdown(rows: Any, keys: tuple[str, ...] | list[str] = ()) -> list[dict[str, Any]]:
    counts = {str(k): int(v) for k, v in rows}
    out = [{"key": k, "value": counts.pop(k, 0)} for k in keys]
    out += [{"key": k, "value": v} for k, v in sorted(counts.items(), key=lambda kv: -kv[1])]
    return out


def created_by(db: Session, period: Period, column: Any, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    rows = db.execute(
        select(column, func.count()).where(_in_period(Invitation.created_at, period)).group_by(column)
    ).all()
    return _breakdown(rows, keys)


def status_snapshot(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(select(Invitation.status, func.count()).group_by(Invitation.status)).all()
    return _breakdown(rows, ("draft", "published"))


# --- Endpoints ----------------------------------------------------------------------------


def overview(db: Session, period: Period) -> dict[str, Any]:
    return {
        "period": period.out(),
        "generated_at": datetime.now(UTC),
        "metrics": [
            new_accounts(db, period),
            metric("new_invitations", "period", "invitations",
                   _count(db, Invitation, _in_period(Invitation.created_at, period))),
            published_now(db),
            rsvp_responses(db, period),
            first_time_publishers(db, period),
            page_view_metric(db, period, "site_page_views", WEBSITE_SURFACES),
            page_view_metric(db, period, "invitation_page_views", ("invitation",)),
        ],
        "invitations_by_category": created_by(db, period, Invitation.category, registry.CATEGORY_IDS),
        "status_snapshot": status_snapshot(db),
    }


def _local_day(column: Any, timezone: str) -> Any:
    return cast(func.timezone(timezone, column), Date)


def _series(db: Session, period: Period, surfaces: tuple[str, ...]) -> list[dict[str, Any]]:
    day = _local_day(PageViewCount.bucket_start, period.timezone)
    rows = db.execute(
        select(day, func.sum(PageViewCount.views))
        .where(PageViewCount.surface.in_(surfaces), _in_period(PageViewCount.bucket_start, period))
        .group_by(day)
    ).all()
    by_day = {d: int(v) for d, v in rows}
    return [{"date": d.isoformat(), "value": by_day.get(d, 0)} for d in period.days()]


def _sources(db: Session, period: Period, surfaces: tuple[str, ...]) -> list[dict[str, Any]]:
    rows = db.execute(
        select(PageViewCount.source, func.sum(PageViewCount.views))
        .where(PageViewCount.surface.in_(surfaces), _in_period(PageViewCount.bucket_start, period))
        .group_by(PageViewCount.source)
    ).all()
    return _breakdown(rows, TRAFFIC_SOURCES)


def traffic(db: Session, period: Period) -> dict[str, Any]:
    since = marker(db, "page_views")
    ok = covered(period.from_date, since, period.timezone)
    invitations_with_views: dict[str, Any] = (
        metric("invitations_with_views", "period", "invitations", int(db.scalar(
            select(func.count(func.distinct(PageViewCount.path_key))).where(
                PageViewCount.surface == "invitation", _in_period(PageViewCount.bucket_start, period)
            )
        ) or 0), since=since)
        if ok else _tracking_gate("invitations_with_views", "period", "invitations", period, since) or {}
    )
    return {
        "period": period.out(),
        "generated_at": datetime.now(UTC),
        "tracking_since": since,
        "website": {
            "metrics": [
                page_view_metric(db, period, "site_page_views", WEBSITE_SURFACES),
                page_view_metric(db, period, "gallery_views", ("gallery",)),
                page_view_metric(db, period, "template_preview_views", ("template_preview",)),
                new_accounts(db, period),
            ],
            "series": _series(db, period, WEBSITE_SURFACES) if ok else [],
            "sources": _sources(db, period, WEBSITE_SURFACES) if ok else [],
        },
        "invitations": {
            "metrics": [
                page_view_metric(db, period, "invitation_page_views", ("invitation",)),
                invitations_with_views,
                unavailable("unique_visitors", "period", "people", "not_tracked"),
            ],
            "series": _series(db, period, ("invitation",)) if ok else [],
            "sources": _sources(db, period, ("invitation",)) if ok else [],
        },
    }


def _cohort(db: Session, cohort_from: date, cohort_to: date, timezone: str, now: datetime) -> dict[str, Any]:
    zone = ZoneInfo(timezone)
    start, end = _day_start(cohort_from, zone), _day_start(cohort_to + timedelta(days=1), zone)
    base: dict[str, Any] = {
        "from": cohort_from.isoformat(), "to": cohort_to.isoformat(), "window_days": COHORT_WINDOW_DAYS,
        "registered": None, "steps": [], "median_days_to_first_publish": None,
    }
    since = marker(db, "product_events")
    if since is None or not covered(cohort_from, since, timezone):
        return {**base, "status": "unavailable", "reason": "not_tracked" if since is None else "not_tracked_before"}

    window = timedelta(days=COHORT_WINDOW_DAYS)
    cohort = (
        select(User.id.label("user_id"), User.created_at.label("registered_at"))
        .where(User.created_at >= start, User.created_at < end, User.created_at >= since)
        .subquery()
    )

    def first(event: str) -> Any:
        return (
            select(ProductEvent.user_id.label("user_id"), func.min(ProductEvent.occurred_at).label("at"))
            .join(cohort, cohort.c.user_id == ProductEvent.user_id)
            .where(ProductEvent.event == event, ProductEvent.occurred_at <= cohort.c.registered_at + window)
            .group_by(ProductEvent.user_id)
            .subquery()
        )

    registered = int(db.scalar(select(func.count()).select_from(cohort)) or 0)
    steps = [{"key": "registered", "users": registered, "rate": 1.0 if registered else None}]
    for key, event in (
        ("invitation_created", "invitation_created"),
        ("template_selected", "template_selected"),
        ("first_published", "invitation_published"),
    ):
        users = int(db.scalar(select(func.count()).select_from(first(event))) or 0)
        steps.append({"key": key, "users": users, "rate": round(users / registered, 4) if registered else None})

    published = first("invitation_published")
    median = db.scalar(
        select(func.percentile_cont(0.5).within_group(
            func.extract("epoch", published.c.at - cohort.c.registered_at) / 86400.0
        )).select_from(published.join(cohort, cohort.c.user_id == published.c.user_id))
    )
    complete = end + window <= now
    return {
        **base,
        "status": "ok" if complete else "partial",
        **({} if complete else {"reason": "observation_open"}),
        "registered": registered,
        "steps": steps,
        "median_days_to_first_publish": round(float(median), 1) if median is not None else None,
    }


def growth(
    db: Session, period: Period, cohort_from: date | None, cohort_to: date | None, *, now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    today = now.astimezone(ZoneInfo(period.timezone)).date()
    cohort_to = cohort_to or (today - timedelta(days=COHORT_WINDOW_DAYS + 1))
    cohort_from = cohort_from or (cohort_to - timedelta(days=COHORT_WINDOW_DAYS - 1))
    if cohort_from < MIN_DATE or cohort_to < MIN_DATE:
        raise PeriodError("Dates before 2000 are not supported.")
    if cohort_to > today:
        raise PeriodError("The cohort cannot end in the future.")
    if cohort_from > cohort_to:
        raise PeriodError("The cohort start must be on or before its end.")
    if (cohort_to - cohort_from).days + 1 > MAX_PERIOD_DAYS:
        raise PeriodError(f"Choose a cohort of at most {MAX_PERIOD_DAYS} days.")
    return {
        "period": period.out(),
        "generated_at": now,
        "tracking_since": marker(db, "product_events"),
        "metrics": [new_accounts(db, period), first_time_publishers(db, period)],
        "cohort": _cohort(db, cohort_from, cohort_to, period.timezone, now),
    }


DRAFT_AGE_BUCKETS = ("lt_7d", "d7_30", "d30_90", "gt_90d")


def events(db: Session, period: Period) -> dict[str, Any]:
    r = InvitationRsvpResponse
    in_period = _in_period(r.created_at, period)
    attending = db.execute(
        select(
            func.count().filter(r.attendance == "attending"),
            func.count().filter(r.attendance == "not_attending"),
            func.coalesce(func.sum(r.party_size).filter(r.attendance == "attending"), 0),
        ).where(in_period)
    ).one()
    # RSVP check-in exists only where the check-in feature is present (migration rsvp_checkin).
    checked_in_col = getattr(r, "checked_in_people", None)
    checked_in = (
        metric("checked_in_people", "snapshot", "people",
               int(db.scalar(select(func.coalesce(func.sum(checked_in_col), 0))) or 0))
        if checked_in_col is not None
        else unavailable("checked_in_people", "snapshot", "people", "not_supported")
    )

    now = func.now()
    age = case(
        (Invitation.created_at > now - timedelta(days=7), literal("lt_7d")),
        (Invitation.created_at > now - timedelta(days=30), literal("d7_30")),
        (Invitation.created_at > now - timedelta(days=90), literal("d30_90")),
        else_=literal("gt_90d"),
    )
    drafts = db.execute(select(age, func.count()).where(Invitation.status == "draft").group_by(age)).all()
    published_with_template = int(db.scalar(
        select(func.count()).select_from(Invitation)
        .join(InvitationPublication, InvitationPublication.id == Invitation.published_publication_id)
        .where(Invitation.status == "published", InvitationPublication.theme_id.is_not(None))
    ) or 0)
    return {
        "period": period.out(),
        "generated_at": datetime.now(UTC),
        "metrics": [
            published_now(db),
            rsvp_responses(db, period),
            metric("rsvp_attending_responses", "period", "responses", int(attending[0])),
            metric("rsvp_declined_responses", "period", "responses", int(attending[1])),
            metric("expected_people", "period", "people", int(attending[2])),
            checked_in,
            unavailable("guest_nonresponse", "snapshot", "people", "not_supported"),
        ],
        "created_by_category": created_by(db, period, Invitation.category, registry.CATEGORY_IDS),
        "created_by_variant": created_by(db, period, Invitation.variant, registry.VARIANT_IDS),
        "drafts_by_age": _breakdown(drafts, DRAFT_AGE_BUCKETS),
        "templates": {
            "selected_now": _count(db, Invitation, Invitation.theme_id.is_not(None)),
            "published_now": published_with_template,
        },
    }


def _template_catalog() -> list[dict[str, Any]]:
    data = _load_registry_json()
    temuvibe = {t["id"]: t for t in data.get("templates", [])}
    legacy = data.get("legacyTemplates", {})
    ids = sorted(SELECTABLE_THEME_IDS | set(temuvibe))
    items = []
    for theme_id in ids:
        if theme_id in temuvibe:
            items.append({"id": theme_id, "family": "temuvibe", "categories": list(temuvibe[theme_id].get("categories", [])),
                          "variants": temuvibe[theme_id].get("variants")})
        else:
            items.append({"id": theme_id, "family": "catalog", "categories": list(legacy.get("categories", [])),
                          "variants": list(legacy.get("variants", [])) or None})
    return items


def _load_registry_json() -> dict[str, Any]:
    import json
    from pathlib import Path

    path = Path(registry.__file__).with_name("invitation_registry.json")
    return dict(json.loads(path.read_text(encoding="utf-8")))


def templates(db: Session, period: Period) -> dict[str, Any]:
    selected = dict(db.execute(
        select(Invitation.theme_id, func.count()).where(Invitation.theme_id.is_not(None)).group_by(Invitation.theme_id)
    ).all())
    published = dict(db.execute(
        select(InvitationPublication.theme_id, func.count())
        .join(Invitation, Invitation.published_publication_id == InvitationPublication.id)
        .where(Invitation.status == "published")
        .group_by(InvitationPublication.theme_id)
    ).all())
    since = marker(db, "product_events")
    ok = covered(period.from_date, since, period.timezone)
    sel_events: dict[str, int] = {}
    pub_events: dict[str, int] = {}
    if ok:
        theme = ProductEvent.properties["theme_id"].astext
        first_publication = ProductEvent.properties["first"].astext == "true"
        for event, target, extra in (
            ("template_selected", sel_events, True),
            ("invitation_published", pub_events, first_publication),  # republishes are not counted again
        ):
            for theme_id, n in db.execute(
                select(theme, func.count())
                .where(ProductEvent.event == event, _in_period(ProductEvent.occurred_at, period), theme.is_not(None), extra)
                .group_by(theme)
            ).all():
                target[theme_id] = int(n)

    def period_metric(key: str, counts: dict[str, int], theme_id: str) -> dict[str, Any]:
        if not ok:
            return _tracking_gate(key, "period", "invitations", period, since) or {}
        return metric(key, "period", "invitations", counts.get(theme_id, 0), since=since)

    catalog = _template_catalog()
    known = {t["id"] for t in catalog}
    # Ids still used by invitations but no longer in the catalog are listed too.
    for theme_id in sorted((set(selected) | set(published)) - known):
        catalog.append({"id": theme_id, "family": "catalog", "categories": [], "variants": None})
    items = [
        {
            **t,
            "selectable": t["id"] in SELECTABLE_THEME_IDS,
            "selected_now": int(selected.get(t["id"], 0)),
            "published_now": int(published.get(t["id"], 0)),
            "selected_in_period": period_metric("templates_selected", sel_events, t["id"]),
            "published_in_period": period_metric("templates_published", pub_events, t["id"]),
        }
        for t in catalog
    ]
    items.sort(key=lambda t: (-t["selected_now"], t["id"]))
    return {"generated_at": datetime.now(UTC), "tracking_since": since, "period": period.out(), "items": items}

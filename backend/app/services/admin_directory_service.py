"""Admin lists and read-only detail views of accounts and invitations.

Organizer details (email, name) are shown to support roles; guest data never is: RSVP
replies appear only as counts. Opening a detail view is audited by the route.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Select, exists, func, literal, or_, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import (
    AdminRoleGrant,
    Invitation,
    InvitationAsset,
    InvitationPublication,
    InvitationRsvpResponse,
    InvitationSession,
    User,
    UserSession,
)


def _like(q: str) -> str:
    escaped = q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _page(db: Session, stmt: Select[Any], page: int, page_size: int) -> tuple[int, list[Any]]:
    total = int(db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0)
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return total, list(rows)


def _roles_by_user(db: Session, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    out: dict[uuid.UUID, list[str]] = {}
    if user_ids:
        for uid, role in db.execute(
            select(AdminRoleGrant.user_id, AdminRoleGrant.role).where(AdminRoleGrant.user_id.in_(user_ids))
            .order_by(AdminRoleGrant.role)
        ):
            out.setdefault(uid, []).append(role)
    return out


def list_users(db: Session, *, q: str | None, status: str | None, page: int, page_size: int) -> dict[str, Any]:
    invitation_count = (
        select(func.count()).where(Invitation.owner_id == User.id).correlate(User).scalar_subquery()
    )
    published_count = (
        select(func.count()).where(Invitation.owner_id == User.id, Invitation.status == "published")
        .correlate(User).scalar_subquery()
    )
    last_seen = select(func.max(UserSession.last_seen_at)).where(UserSession.user_id == User.id).correlate(User).scalar_subquery()
    stmt = select(User, invitation_count, published_count, last_seen).order_by(User.created_at.desc(), User.id)
    if q and q.strip():
        pattern = _like(q)
        stmt = stmt.where(or_(func.lower(User.email).like(pattern, escape="\\"), func.lower(User.full_name).like(pattern, escape="\\")))
    if status == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif status == "inactive":
        stmt = stmt.where(User.is_active.is_(False))
    total, rows = _page(db, stmt, page, page_size)
    roles = _roles_by_user(db, [r[0].id for r in rows])
    items = [
        {
            "id": u.id, "email": u.email, "full_name": u.full_name, "is_active": u.is_active,
            "created_at": u.created_at, "last_seen_at": seen,
            "invitation_count": int(inv or 0), "published_count": int(pub or 0), "roles": roles.get(u.id, []),
        }
        for u, inv, pub, seen in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def get_user(db: Session, user_id: uuid.UUID) -> dict[str, Any]:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("Account not found.")
    now = datetime.now(UTC)
    last_seen = db.scalar(select(func.max(UserSession.last_seen_at)).where(UserSession.user_id == user.id))
    active_sessions = db.scalar(
        select(func.count()).select_from(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at > now)
    )
    invitations = db.scalars(
        select(Invitation).where(Invitation.owner_id == user.id).order_by(Invitation.created_at.desc())
    ).all()
    return {
        "id": user.id, "email": user.email, "full_name": user.full_name, "is_active": user.is_active,
        "created_at": user.created_at, "last_seen_at": last_seen, "active_sessions": int(active_sessions or 0),
        "roles": _roles_by_user(db, [user.id]).get(user.id, []),
        "invitations": [
            {"id": i.id, "title": i.title, "category": i.category, "variant": i.variant, "status": i.status,
             "created_at": i.created_at, "published_at": i.published_at}
            for i in invitations
        ],
    }


def list_invitations(
    db: Session, *, q: str | None, category: str | None, variant: str | None, status: str | None,
    event_from: date | None, event_to: date | None, page: int, page_size: int,
) -> dict[str, Any]:
    first_event = (
        select(func.min(InvitationSession.date)).where(InvitationSession.invitation_id == Invitation.id)
        .correlate(Invitation).scalar_subquery()
    )
    responses = (
        select(func.count()).where(InvitationRsvpResponse.invitation_id == Invitation.id)
        .correlate(Invitation).scalar_subquery()
    )
    stmt = (
        select(Invitation, User.id, User.email, User.full_name, first_event, responses)
        .join(User, User.id == Invitation.owner_id)
        .order_by(Invitation.updated_at.desc(), Invitation.id)
    )
    if q and q.strip():
        pattern = _like(q)
        stmt = stmt.where(or_(
            func.lower(func.coalesce(Invitation.title, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(Invitation.slug, "")).like(pattern, escape="\\"),
            func.lower(User.email).like(pattern, escape="\\"),
        ))
    if category:
        stmt = stmt.where(Invitation.category == category)
    if variant:
        stmt = stmt.where(Invitation.variant == variant)
    if status:
        stmt = stmt.where(Invitation.status == status)
    if event_from or event_to:
        cond = [InvitationSession.invitation_id == Invitation.id, InvitationSession.date.is_not(None)]
        if event_from:
            cond.append(InvitationSession.date >= event_from)
        if event_to:
            cond.append(InvitationSession.date <= event_to)
        stmt = stmt.where(exists(select(InvitationSession.id).where(*cond)))
    total, rows = _page(db, stmt, page, page_size)
    items = [
        {
            "id": i.id, "title": i.title, "category": i.category, "variant": i.variant, "status": i.status,
            "slug": i.slug, "theme_id": i.theme_id,
            "owner": {"id": oid, "email": email, "full_name": name},
            "created_at": i.created_at, "updated_at": i.updated_at, "published_at": i.published_at,
            "first_event_date": ev, "rsvp_responses": int(n or 0),
        }
        for i, oid, email, name, ev, n in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def get_invitation(db: Session, invitation_id: uuid.UUID) -> dict[str, Any]:
    inv = db.get(Invitation, invitation_id)
    if inv is None:
        raise NotFoundError("Invitation not found.")
    owner = db.get(User, inv.owner_id)
    assert owner is not None
    r = InvitationRsvpResponse
    rsvp = db.execute(
        select(
            func.count(),
            func.count().filter(r.attendance == "attending"),
            func.count().filter(r.attendance == "not_attending"),
            func.coalesce(func.sum(r.party_size).filter(r.attendance == "attending"), 0),
            func.coalesce(func.sum(r.checked_in_people), 0) if hasattr(r, "checked_in_people") else literal(None),
        ).where(r.invitation_id == inv.id)
    ).one()
    assets = db.execute(
        select(func.count(), func.coalesce(func.sum(InvitationAsset.bytes), 0)).where(InvitationAsset.invitation_id == inv.id)
    ).one()
    sessions = db.scalars(
        select(InvitationSession).where(InvitationSession.invitation_id == inv.id).order_by(InvitationSession.position)
    ).all()
    published_revision = (
        db.scalar(select(InvitationPublication.revision).where(InvitationPublication.id == inv.published_publication_id))
        if inv.published_publication_id else None
    )
    return {
        "id": inv.id, "title": inv.title, "category": inv.category, "variant": inv.variant, "status": inv.status,
        "slug": inv.slug, "theme_id": inv.theme_id, "locale": inv.locale, "timezone": inv.timezone,
        "owner": {"id": owner.id, "email": owner.email, "full_name": owner.full_name},
        "created_at": inv.created_at, "updated_at": inv.updated_at, "published_at": inv.published_at,
        "has_unpublished_changes": inv.has_unpublished_changes,
        "revision": inv.revision, "published_revision": published_revision,
        # Session type/title/date/time only: venue and address are left out of the admin view.
        "sessions": [
            {"type": s.type, "title": s.title, "date": s.date, "start_time": s.start_time, "end_time": s.end_time}
            for s in sessions
        ],
        "rsvp": {
            "responses": int(rsvp[0]), "attending": int(rsvp[1]), "declined": int(rsvp[2]),
            "expected_people": int(rsvp[3]), "checked_in_people": None if rsvp[4] is None else int(rsvp[4]),
        },
        "assets": {"count": int(assets[0]), "bytes": int(assets[1])},
    }

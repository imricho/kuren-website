"""Platform-admin roles, grants and the audit trail."""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.admin_roles import ROLES, permissions_for
from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import AdminAuditEvent, AdminRoleGrant, User


class LastSuperAdminError(ConflictError):
    code = "last_super_admin"


class UnknownRoleError(AppError):
    status_code = 422
    code = "validation_error"


@dataclass(frozen=True)
class AdminContext:
    """The signed-in admin, resolved once per request by `require_admin`."""

    user: User
    roles: frozenset[str]
    permissions: frozenset[str]

    def can(self, permission: str) -> bool:
        return permission in self.permissions


def roles_of(db: Session, user_id: uuid.UUID) -> frozenset[str]:
    return frozenset(db.scalars(select(AdminRoleGrant.role).where(AdminRoleGrant.user_id == user_id)))


def context_for(db: Session, user: User) -> AdminContext | None:
    roles = roles_of(db, user.id)
    if not roles:
        return None
    return AdminContext(user=user, roles=roles, permissions=permissions_for(roles))


def audit(
    db: Session,
    *,
    action: str,
    target_type: str,
    target_id: str | None,
    actor: User | None,
    details: dict[str, Any] | None = None,
) -> None:
    """Add an audit row to the current transaction (the caller commits).

    `details` must only hold ids and enum values: no guest data, contact details or tokens.
    """
    db.add(AdminAuditEvent(
        actor_user_id=actor.id if actor else None,
        actor_label="admin" if actor else "cli",
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details or {},
    ))


def _check_role(role: str) -> None:
    if role not in ROLES:
        raise UnknownRoleError(f"Unknown role. Use one of: {', '.join(ROLES)}.")


def grant(db: Session, *, email: str, role: str, actor: User | None) -> User:
    _check_role(role)
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.is_active:
        raise NotFoundError("No active account with that email. The person must register first.")
    exists = db.scalar(select(AdminRoleGrant.id).where(AdminRoleGrant.user_id == user.id, AdminRoleGrant.role == role))
    if exists is not None:
        raise ConflictError("That account already has this role.")
    db.add(AdminRoleGrant(user_id=user.id, role=role, granted_by=actor.id if actor else None))
    audit(db, action="role.granted", target_type="user", target_id=str(user.id), actor=actor, details={"role": role})
    try:
        db.commit()
    except IntegrityError:  # a concurrent identical grant won
        db.rollback()
        raise ConflictError("That account already has this role.") from None
    return user


def revoke(db: Session, *, user_id: uuid.UUID, role: str, actor: User | None) -> None:
    _check_role(role)
    # Serialise grant changes so two admins cannot remove the last two super admins at once.
    db.execute(select(AdminRoleGrant.id).where(AdminRoleGrant.role == "super_admin").with_for_update())
    row = db.scalar(select(AdminRoleGrant).where(AdminRoleGrant.user_id == user_id, AdminRoleGrant.role == role))
    if row is None:
        db.rollback()
        raise NotFoundError("That account does not have this role.")
    if role == "super_admin":
        remaining = db.scalar(
            # Only ACTIVE super admins count: a deactivated one cannot sign in to recover access.
            select(func.count()).select_from(AdminRoleGrant)
            .join(User, User.id == AdminRoleGrant.user_id)
            .where(AdminRoleGrant.role == "super_admin", AdminRoleGrant.user_id != user_id, User.is_active.is_(True))
        )
        if not remaining:
            db.rollback()
            raise LastSuperAdminError("At least one active super admin must remain.")
    db.execute(delete(AdminRoleGrant).where(AdminRoleGrant.id == row.id))
    audit(db, action="role.revoked", target_type="user", target_id=str(user_id), actor=actor, details={"role": role})
    db.commit()


def list_admins(db: Session) -> list[dict[str, Any]]:
    granter = User.__table__.alias("granter")
    rows = db.execute(
        select(User.id, User.email, User.full_name, AdminRoleGrant.role, AdminRoleGrant.granted_at, granter.c.email)
        .join(AdminRoleGrant, AdminRoleGrant.user_id == User.id)
        .outerjoin(granter, granter.c.id == AdminRoleGrant.granted_by)
        .order_by(User.email, AdminRoleGrant.role)
    ).all()
    out: dict[uuid.UUID, dict[str, Any]] = {}
    for user_id, email, name, role, granted_at, granted_by_email in rows:
        entry = out.setdefault(user_id, {"user_id": user_id, "email": email, "full_name": name, "roles": []})
        entry["roles"].append({"role": role, "granted_at": granted_at, "granted_by_email": granted_by_email})
    return list(out.values())


def list_audit(db: Session, *, page: int, page_size: int) -> dict[str, Any]:
    total = db.scalar(select(func.count()).select_from(AdminAuditEvent)) or 0
    rows = db.execute(
        select(AdminAuditEvent, User.email)
        .outerjoin(User, User.id == AdminAuditEvent.actor_user_id)
        .order_by(AdminAuditEvent.occurred_at.desc(), AdminAuditEvent.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        {
            "id": e.id, "occurred_at": e.occurred_at, "actor_email": email, "actor_label": e.actor_label,
            "action": e.action, "target_type": e.target_type, "target_id": e.target_id, "details": e.details,
        }
        for e, email in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}

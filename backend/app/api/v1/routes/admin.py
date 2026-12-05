"""Platform-admin API (`/api/v1/admin/*`). See docs/admin/api-contract.md.

Every route sits behind `require_admin` (router dependency) and declares its permission.
Responses are `Cache-Control: no-store` (OwnerNoStoreMiddleware).
"""

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, EmailStr

from app.api.admin_deps import Admin, require_admin, require_permission
from app.api.deps import AppSettings, DbSession
from app.core.admin_roles import ROLES
from app.core.errors import NotFoundError
from app.core.invitation_registry import CATEGORY_IDS, VARIANT_IDS
from app.services import admin_access_service, admin_directory_service, admin_metrics_service, ops_service
from app.services.admin_access_service import AdminContext

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

MetricsReader = Annotated[AdminContext, Depends(require_permission("metrics:read"))]
UsersReader = Annotated[AdminContext, Depends(require_permission("users:read"))]
InvitationsReader = Annotated[AdminContext, Depends(require_permission("invitations:read"))]
OpsReader = Annotated[AdminContext, Depends(require_permission("operations:read"))]
AccessReader = Annotated[AdminContext, Depends(require_permission("access:read"))]
AccessManager = Annotated[AdminContext, Depends(require_permission("access:manage"))]

FromDate = Annotated[date | None, Query(alias="from")]
ToDate = Annotated[date | None, Query(alias="to")]
Tz = Annotated[str | None, Query(max_length=64)]
PageNo = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
SearchQ = Annotated[str | None, Query(max_length=120)]


def _period(from_: date | None, to: date | None, tz: str | None) -> admin_metrics_service.Period:
    return admin_metrics_service.make_period(from_, to, tz)


def _uuid(value: str, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise NotFoundError(f"{what} not found.") from None


@router.get("/me")
def me(admin: Admin) -> dict[str, Any]:
    return {
        "user": {"id": admin.user.id, "email": admin.user.email, "full_name": admin.user.full_name},
        "roles": sorted(admin.roles),
        "permissions": sorted(admin.permissions),
    }


# --- Metrics ------------------------------------------------------------------------------


@router.get("/metrics/overview")
def overview(
    admin: MetricsReader, db: DbSession, settings: AppSettings,
    from_: FromDate = None, to: ToDate = None, tz: Tz = None,
) -> dict[str, Any]:
    out = admin_metrics_service.overview(db, _period(from_, to, tz))
    out["needs_attention"] = (
        ops_service.needs_attention(ops_service.operations(db, settings)) if admin.can("operations:read") else None
    )
    return out


@router.get("/metrics/traffic")
def traffic(admin: MetricsReader, db: DbSession, from_: FromDate = None, to: ToDate = None, tz: Tz = None) -> dict[str, Any]:
    return admin_metrics_service.traffic(db, _period(from_, to, tz))


@router.get("/metrics/growth")
def growth(
    admin: MetricsReader, db: DbSession, from_: FromDate = None, to: ToDate = None, tz: Tz = None,
    cohort_from: date | None = None, cohort_to: date | None = None,
) -> dict[str, Any]:
    return admin_metrics_service.growth(db, _period(from_, to, tz), cohort_from, cohort_to)


@router.get("/metrics/events")
def events(admin: MetricsReader, db: DbSession, from_: FromDate = None, to: ToDate = None, tz: Tz = None) -> dict[str, Any]:
    return admin_metrics_service.events(db, _period(from_, to, tz))


@router.get("/templates")
def templates(admin: MetricsReader, db: DbSession, from_: FromDate = None, to: ToDate = None, tz: Tz = None) -> dict[str, Any]:
    return admin_metrics_service.templates(db, _period(from_, to, tz))


# --- Users & invitations ------------------------------------------------------------------


@router.get("/users")
def list_users(
    admin: UsersReader, db: DbSession, q: SearchQ = None,
    status_: Annotated[Literal["active", "inactive"] | None, Query(alias="status")] = None,
    page: PageNo = 1, page_size: PageSize = 25,
) -> dict[str, Any]:
    return admin_directory_service.list_users(db, q=q, status=status_, page=page, page_size=page_size)


@router.get("/users/{user_id}")
def get_user(user_id: str, admin: UsersReader, db: DbSession) -> dict[str, Any]:
    out = admin_directory_service.get_user(db, _uuid(user_id, "Account"))
    admin_access_service.audit(db, action="user.viewed", target_type="user", target_id=str(out["id"]), actor=admin.user)
    db.commit()
    return out


@router.get("/invitations")
def list_invitations(
    admin: InvitationsReader, db: DbSession, q: SearchQ = None,
    category: Annotated[str | None, Query(max_length=20)] = None,
    variant: Annotated[str | None, Query(max_length=40)] = None,
    status_: Annotated[Literal["draft", "published"] | None, Query(alias="status")] = None,
    event_from: date | None = None, event_to: date | None = None,
    page: PageNo = 1, page_size: PageSize = 25,
) -> dict[str, Any]:
    # Unknown category/variant ids simply match nothing.
    return admin_directory_service.list_invitations(
        db, q=q, category=category if category in CATEGORY_IDS or category is None else "__none__",
        variant=variant if variant in VARIANT_IDS or variant is None else "__none__",
        status=status_, event_from=event_from, event_to=event_to, page=page, page_size=page_size,
    )


@router.get("/invitations/{invitation_id}")
def get_invitation(invitation_id: str, admin: InvitationsReader, db: DbSession) -> dict[str, Any]:
    out = admin_directory_service.get_invitation(db, _uuid(invitation_id, "Invitation"))
    admin_access_service.audit(
        db, action="invitation.viewed", target_type="invitation", target_id=str(out["id"]), actor=admin.user
    )
    db.commit()
    return out


# --- Operations ---------------------------------------------------------------------------


@router.get("/operations")
def operations(admin: OpsReader, db: DbSession, settings: AppSettings) -> dict[str, Any]:
    return ops_service.operations(db, settings)


# --- Access -------------------------------------------------------------------------------


class GrantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: Literal[ROLES]  # type: ignore[valid-type]


@router.get("/access/admins")
def list_admins(admin: AccessReader, db: DbSession) -> dict[str, Any]:
    return {"items": admin_access_service.list_admins(db)}


@router.post("/access/grants", status_code=status.HTTP_201_CREATED)
def grant_role(payload: GrantRequest, admin: AccessManager, db: DbSession) -> dict[str, Any]:
    user = admin_access_service.grant(db, email=payload.email, role=payload.role, actor=admin.user)
    return next(a for a in admin_access_service.list_admins(db) if a["user_id"] == user.id)


@router.delete("/access/grants/{user_id}/{role}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_role(user_id: str, role: str, admin: AccessManager, db: DbSession) -> Response:
    admin_access_service.revoke(db, user_id=_uuid(user_id, "Account"), role=role, actor=admin.user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/access/audit")
def audit_log(admin: AccessReader, db: DbSession, page: PageNo = 1, page_size: PageSize = 50) -> dict[str, Any]:
    return admin_access_service.list_audit(db, page=page, page_size=page_size)

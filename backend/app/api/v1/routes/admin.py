"""Platform-admin API (`/api/v1/admin/*`). See docs/admin/api-contract.md.

Every route sits behind `require_admin` (router dependency) and declares its permission.
Responses are `Cache-Control: no-store` (OwnerNoStoreMiddleware).
"""

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.api.admin_deps import Admin, AdminSessionDep, require_admin, require_permission
from app.api.deps import AppSettings, DbSession
from app.core.admin_roles import ROLES
from app.core.errors import NotFoundError
from app.core.invitation_registry import CATEGORY_IDS, VARIANT_IDS
from app.services import (
    admin_access_service,
    admin_directory_service,
    admin_metrics_service,
    admin_mfa_service,
    ops_service,
)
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


# --- Two-factor authentication -------------------------------------------------------------
# Signed-in, fresh admin session required, but not a verified one (this is how it gets verified).

mfa_router = APIRouter(prefix="/admin/mfa", tags=["admin"])


class MfaCode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Annotated[str, Field(min_length=6, max_length=12)]


class MfaVerify(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Annotated[str | None, Field(min_length=6, max_length=12)] = None
    recovery_code: Annotated[str | None, Field(min_length=8, max_length=32)] = None

    @model_validator(mode="after")
    def _one_of(self) -> "MfaVerify":
        if (self.code is None) == (self.recovery_code is None):
            raise ValueError("Send either code or recovery_code.")
        return self


@mfa_router.get("/status")
def mfa_status(session: AdminSessionDep, db: DbSession) -> dict[str, Any]:
    user_id = session.context.user.id
    return {
        "enrolled": admin_mfa_service.is_enrolled(db, user_id),
        "verified": session.mfa_verified,
        "recovery_codes_remaining": admin_mfa_service.remaining_recovery_codes(db, user_id),
    }


@mfa_router.post("/enroll")
def mfa_enroll(session: AdminSessionDep, db: DbSession, response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    e = admin_mfa_service.start_enrollment(db, session.context.user)
    return {"secret": e.secret, "otpauth_uri": e.otpauth_uri, "qr_svg": e.qr_svg}


@mfa_router.post("/enroll/confirm")
def mfa_enroll_confirm(body: MfaCode, session: AdminSessionDep, db: DbSession, response: Response) -> dict[str, list[str]]:
    response.headers["Cache-Control"] = "no-store"
    codes = admin_mfa_service.confirm_enrollment(db, session.context.user, body.code, session.token_hash)
    return {"recovery_codes": codes}


@mfa_router.post("/verify", status_code=status.HTTP_204_NO_CONTENT)
def mfa_verify(body: MfaVerify, session: AdminSessionDep, db: DbSession) -> Response:
    admin_mfa_service.verify(
        db, session.context.user, session.token_hash, code=body.code, recovery_code=body.recovery_code
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@mfa_router.post("/recovery-codes")
def mfa_recovery_codes(body: MfaCode, admin: Admin, db: DbSession, response: Response) -> dict[str, list[str]]:
    response.headers["Cache-Control"] = "no-store"
    return {"recovery_codes": admin_mfa_service.regenerate_recovery_codes(db, admin.user, body.code)}

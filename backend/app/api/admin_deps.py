"""Server-side authorization for every platform-admin endpoint.

Checks, in order (each failing request stops at the first):
1. signed in → else 401 `not_authenticated`;
2. browser did not mark the request cross-site → else 403;
3. session signed in within ADMIN_SESSION_MAX_AGE_HOURS → else 401 `reauth_required`;
4. holds an admin role → else 403 `admin_required`;
5. this session passed the TOTP check (ADMIN_MFA_REQUIRED) → else 401 `mfa_required`;
6. the endpoint's permission (`require_permission`) → else 403 `permission_denied`.
The MFA set-up/verify endpoints use `require_admin_session` (steps 1-4 only).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select

from app.api.deps import AppSettings, CurrentUser, DbSession, get_session_token
from app.core import security
from app.core.errors import AppError, NotAuthenticatedError, PermissionDeniedError
from app.models import UserSession
from app.services import admin_access_service, admin_mfa_service
from app.services.admin_access_service import AdminContext


class AdminRequiredError(AppError):
    status_code = 403
    code = "admin_required"


class ReauthRequiredError(NotAuthenticatedError):
    code = "reauth_required"


class MfaRequiredError(NotAuthenticatedError):
    code = "mfa_required"
    message = "Enter the code from your authenticator app to continue."


@dataclass(frozen=True)
class AdminSession:
    context: AdminContext
    token_hash: str
    mfa_verified: bool


def require_admin_session(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    token: Annotated[str | None, Depends(get_session_token)],
) -> AdminSession:
    # Admin APIs are only called by the admin app itself. Refuse requests a browser marks as
    # coming from another site (e.g. a link that would otherwise record a `user.viewed` audit
    # row, or a page on another allowed origin). Older browsers send no header: allowed.
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        raise PermissionDeniedError("Admin requests must come from the admin app.")
    token_hash = security.hash_session_token(token or "")
    row = db.execute(
        select(UserSession.created_at, UserSession.mfa_verified_at).where(UserSession.token_hash == token_hash)
    ).first()
    max_age = timedelta(hours=settings.admin_session_max_age_hours)
    if row is None or datetime.now(UTC) - row.created_at > max_age:
        raise ReauthRequiredError("For the admin workspace, please sign in again.")
    context = admin_access_service.context_for(db, user)
    if context is None:
        raise AdminRequiredError("This account does not have admin access.")
    return AdminSession(context=context, token_hash=token_hash, mfa_verified=row.mfa_verified_at is not None)


AdminSessionDep = Annotated[AdminSession, Depends(require_admin_session)]


def require_admin(request: Request, session: AdminSessionDep, db: DbSession, settings: AppSettings) -> AdminContext:
    if settings.admin_mfa_required and not session.mfa_verified:
        raise MfaRequiredError(details={"enrolled": admin_mfa_service.is_enrolled(db, session.context.user.id)})
    request.state.admin = session.context
    return session.context


Admin = Annotated[AdminContext, Depends(require_admin)]


def require_permission(permission: str) -> Callable[[AdminContext], AdminContext]:
    def check(admin: Admin) -> AdminContext:
        if not admin.can(permission):
            raise PermissionDeniedError("Your admin role does not include this.")
        return admin

    check.__name__ = f"require_{permission.replace(':', '_')}"
    return check

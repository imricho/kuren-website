"""Server-side authorization for every platform-admin endpoint.

`require_admin` runs on the whole admin router: unauthenticated → 401, session older than
ADMIN_SESSION_MAX_AGE_HOURS → 401 `reauth_required`, no admin role → 403 `admin_required`.
Each endpoint then declares the permission it needs with `require_permission(...)`.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select

from app.api.deps import AppSettings, CurrentUser, DbSession, get_session_token
from app.core import security
from app.core.errors import AppError, NotAuthenticatedError, PermissionDeniedError
from app.models import UserSession
from app.services import admin_access_service
from app.services.admin_access_service import AdminContext


class AdminRequiredError(AppError):
    status_code = 403
    code = "admin_required"


class ReauthRequiredError(NotAuthenticatedError):
    code = "reauth_required"


def require_admin(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    token: Annotated[str | None, Depends(get_session_token)],
) -> AdminContext:
    # Admin APIs are only called by the admin app itself. Refuse requests a browser marks as
    # coming from another site (e.g. a link that would otherwise record a `user.viewed` audit
    # row, or a page on another allowed origin). Older browsers send no header: allowed.
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        raise PermissionDeniedError("Admin requests must come from the admin app.")
    session_created = db.scalar(
        select(UserSession.created_at).where(UserSession.token_hash == security.hash_session_token(token or ""))
    )
    max_age = timedelta(hours=settings.admin_session_max_age_hours)
    if session_created is None or datetime.now(UTC) - session_created > max_age:
        raise ReauthRequiredError("For the admin workspace, please sign in again.")
    context = admin_access_service.context_for(db, user)
    if context is None:
        raise AdminRequiredError("This account does not have admin access.")
    request.state.admin = context
    return context


Admin = Annotated[AdminContext, Depends(require_admin)]


def require_permission(permission: str) -> Callable[[AdminContext], AdminContext]:
    def check(admin: Admin) -> AdminContext:
        if not admin.can(permission):
            raise PermissionDeniedError("Your admin role does not include this.")
        return admin

    check.__name__ = f"require_{permission.replace(':', '_')}"
    return check

"""Import all models here so Alembic autogenerate and relationships see them."""

from app.models.admin import (
    AdminAuditEvent,
    AdminMfa,
    AdminRecoveryCode,
    AdminRoleGrant,
    InstrumentationMarker,
    OpsRecord,
    PageViewCount,
    ProductEvent,
    RequestMetricHourly,
)
from app.models.invitation import (
    Invitation,
    InvitationAsset,
    InvitationGalleryImage,
    InvitationPublication,
    InvitationRsvpResponse,
    InvitationSession,
    InvitationStoryEntry,
)
from app.models.rate_limit import RateLimitHit
from app.models.user import User
from app.models.user_session import UserSession

__all__ = [
    "AdminAuditEvent",
    "AdminMfa",
    "AdminRecoveryCode",
    "AdminRoleGrant",
    "InstrumentationMarker",
    "OpsRecord",
    "PageViewCount",
    "ProductEvent",
    "RequestMetricHourly",
    "Invitation",
    "InvitationAsset",
    "InvitationGalleryImage",
    "InvitationPublication",
    "InvitationRsvpResponse",
    "InvitationSession",
    "InvitationStoryEntry",
    "RateLimitHit",
    "User",
    "UserSession",
]

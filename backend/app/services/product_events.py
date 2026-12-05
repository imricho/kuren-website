"""Record product-journey events in the caller's transaction (committed with the action).

Properties are registry enum values only (category, variant, theme id): never titles,
names, slugs or anything a guest or organizer typed.
"""

import uuid

from sqlalchemy.orm import Session

from app.models import ProductEvent


def record(
    db: Session,
    event: str,
    *,
    user_id: uuid.UUID | None,
    invitation_id: uuid.UUID | None = None,
    **properties: str | bool | None,
) -> None:
    db.add(ProductEvent(
        event=event,
        user_id=user_id,
        invitation_id=invitation_id,
        properties={k: v for k, v in properties.items() if v is not None},
    ))

"""LOCAL DEVELOPMENT ONLY: create disposable accounts to try every admin role.

    docker compose exec -e QA_ADMIN_PASSWORD=... backend python scripts/seed_admin_qa.py   # create
    docker compose exec backend python scripts/seed_admin_qa.py --remove # delete them again

Accounts (password: the QA_ADMIN_PASSWORD environment variable — required, choose a throwaway value):
  qa-super-admin@example.com  super_admin
  qa-support@example.com      support
  qa-content@example.com      content
  qa-operations@example.com   operations
  qa-organizer@example.com    (no admin role: an ordinary organizer)

Refuses to run unless ENVIRONMENT is development/test AND the database host is local
(localhost or the compose `db` service). Roles are only granted to accounts this script
created itself in the same run: an account someone registered earlier with one of these
emails is never promoted. Grants go through the audited service path (actor "cli").
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import AdminRoleGrant, User  # noqa: E402
from app.services import admin_access_service, auth_service  # noqa: E402

LOCAL_DB_HOSTS = {"localhost", "127.0.0.1", "::1", "db"}
ACCOUNTS = {
    "qa-super-admin@example.com": "super_admin",
    "qa-support@example.com": "support",
    "qa-content@example.com": "content",
    "qa-operations@example.com": "operations",
    "qa-organizer@example.com": None,
}


def main() -> int:
    settings = get_settings()
    if settings.environment not in ("development", "test") or settings.postgres_host not in LOCAL_DB_HOSTS:
        print("Refusing to run: local development databases only.", file=sys.stderr)
        return 1
    password = os.environ.get("QA_ADMIN_PASSWORD", "")
    if "--remove" not in sys.argv and len(password) < 8:
        print("Set QA_ADMIN_PASSWORD (8+ characters).", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        if "--remove" in sys.argv:
            db.execute(delete(User).where(User.email.in_(list(ACCOUNTS))))
            db.commit()
            print("Removed QA accounts (their audit rows keep a NULL actor).")
            return 0
        for email, role in ACCOUNTS.items():
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                has_role = role is None or db.scalar(
                    select(AdminRoleGrant.id).where(AdminRoleGrant.user_id == user.id, AdminRoleGrant.role == role)
                ) is not None
                print(f"{email}\texists ({'ok' if has_role else 'NOT granted: created elsewhere; run --remove first'})")
                continue
            auth_service.register_user(db, email=email, password=password, full_name=email.split("@")[0])
            if role:
                admin_access_service.grant(db, email=email, role=role, actor=None)
            print(f"{email}\t{role or 'organizer'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

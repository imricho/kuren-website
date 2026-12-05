"""Operator command line (run inside the backend container).

  python -m app.cli admin grant   --email you@example.com --role super_admin
  python -m app.cli admin revoke  --email you@example.com --role support
  python -m app.cli admin list
  python -m app.cli admin reset-mfa --email you@example.com
  python -m app.cli ops record    --kind backup --status success [--at 2026-12-05T02:00:00Z] [--note "..."]

`admin grant` is how the FIRST super admin is provisioned: the person registers a normal
account first; nothing is granted automatically and no credentials are created here. Every
grant/revoke/MFA reset is written to the admin audit trail with actor "cli".
`admin reset-mfa` removes a lost authenticator; that admin enrolls again at next sign-in.
`ops record` is meant to be called by backup and restore-test scripts after they finish.
"""

import argparse
import sys
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.admin_roles import ROLES
from app.core.errors import AppError
from app.db.session import SessionLocal
from app.models import User
from app.services import admin_access_service, admin_mfa_service, ops_service


def _admin(args: argparse.Namespace) -> int:
    with SessionLocal() as db:
        if args.action == "list":
            for entry in admin_access_service.list_admins(db):
                roles = ", ".join(r["role"] for r in entry["roles"])
                print(f"{entry['email']}\t{roles}")
            return 0
        if args.action == "grant":
            admin_access_service.grant(db, email=args.email, role=args.role, actor=None)
            print(f"Granted {args.role} to {args.email.strip().lower()}.")
            return 0
        user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if user is None:
            print("No such account.", file=sys.stderr)
            return 1
        if args.action == "reset-mfa":
            admin_mfa_service.reset(db, user, actor=None)
            print(f"Removed two-factor set-up for {user.email}; they enroll again at next admin sign-in.")
            return 0
        admin_access_service.revoke(db, user_id=user.id, role=args.role, actor=None)
        print(f"Revoked {args.role} from {user.email}.")
        return 0


def _ops(args: argparse.Namespace) -> int:
    at = datetime.fromisoformat(args.at.replace("Z", "+00:00")) if args.at else datetime.now(UTC)
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    with SessionLocal() as db:
        ops_service.record(db, kind=args.kind, status=args.status, recorded_at=at, note=args.note)
    print(f"Recorded {args.kind} {args.status} at {at.isoformat()}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    admin = sub.add_parser("admin", help="Manage platform-admin roles")
    admin.add_argument("action", choices=("grant", "revoke", "list", "reset-mfa"))
    admin.add_argument("--email")
    admin.add_argument("--role", choices=ROLES)

    ops = sub.add_parser("ops", help="Record operational outcomes")
    ops.add_argument("action", choices=("record",))
    ops.add_argument("--kind", choices=("backup", "restore_test"), required=True)
    ops.add_argument("--status", choices=("success", "failure"), required=True)
    ops.add_argument("--at", help="ISO time the backup/restore test finished (default: now)")
    ops.add_argument("--note", help="Short note, no personal data (max 200 characters)")

    args = parser.parse_args(argv)
    if args.command == "admin" and args.action in ("grant", "revoke") and (not args.email or not args.role):
        parser.error("--email and --role are required for grant/revoke")
    if args.command == "admin" and args.action == "reset-mfa" and not args.email:
        parser.error("--email is required for reset-mfa")
    try:
        return _admin(args) if args.command == "admin" else _ops(args)
    except AppError as exc:
        print(exc.message if hasattr(exc, "message") else str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

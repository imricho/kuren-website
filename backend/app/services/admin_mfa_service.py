"""TOTP two-factor authentication for platform admins.

- Secrets: random base32 (pyotp), stored Fernet-encrypted with MFA_ENCRYPTION_KEY.
- Codes: RFC 6238, 6 digits, 30-second steps, ±1 step for clock drift, and a step is never
  accepted twice (`last_used_step`), so an observed code cannot be replayed.
- Recovery codes: 10 random one-time codes, only argon2 hashes stored, shown once.
- A successful check marks the *session* (`user_sessions.mfa_verified_at`); admin APIs need it.
- Failed attempts are rate-limited per account and audited (no code values are logged).
"""

import hmac
import io
import secrets
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import pyotp
import segno
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, RateLimitedError
from app.core.rate_limit import RateLimiter
from app.models import AdminMfa, AdminRecoveryCode, User, UserSession
from app.services import admin_access_service

STEP_SECONDS = 30
DRIFT_STEPS = 1
RECOVERY_CODE_COUNT = 10
MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 300

_hasher = PasswordHasher()
mfa_failure_limiter = RateLimiter("mfa_fail", window_seconds=FAILURE_WINDOW_SECONDS)


class InvalidCodeError(AppError):
    status_code = 422
    code = "invalid_code"
    message = "That code is not valid. Check your authenticator app and try again."


class NotEnrolledError(ConflictError):
    code = "not_enrolled"
    message = "Two-factor authentication is not set up for this account."


class MfaNotConfiguredError(AppError):
    status_code = 503
    code = "mfa_not_configured"
    message = "Two-factor authentication is not configured on the server (MFA_ENCRYPTION_KEY)."


@dataclass(frozen=True)
class Enrollment:
    secret: str
    otpauth_uri: str
    qr_svg: str


def _fernet() -> Fernet:
    key = get_settings().mfa_encryption_key
    if not key:
        raise MfaNotConfiguredError()
    try:
        return Fernet(key.encode())
    except ValueError:
        raise MfaNotConfiguredError() from None


def _encrypt(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def _decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        # The key changed: the enrolment cannot be used (reset it with the CLI).
        raise MfaNotConfiguredError("This enrolment cannot be read with the current MFA key; ask for an MFA reset.") from None


def _row(db: Session, user_id: uuid.UUID, *, lock: bool = False) -> AdminMfa | None:
    stmt = select(AdminMfa).where(AdminMfa.user_id == user_id)
    return db.scalar(stmt.with_for_update() if lock else stmt)


def is_enrolled(db: Session, user_id: uuid.UUID) -> bool:
    row = _row(db, user_id)
    return bool(row and row.secret_encrypted)


def remaining_recovery_codes(db: Session, user_id: uuid.UUID) -> int:
    return len(db.scalars(
        select(AdminRecoveryCode.id).where(AdminRecoveryCode.user_id == user_id, AdminRecoveryCode.used_at.is_(None))
    ).all())


def start_enrollment(db: Session, user: User) -> Enrollment:
    row = _row(db, user.id, lock=True)
    if row and row.secret_encrypted:
        db.rollback()
        raise ConflictError("Two-factor authentication is already set up.")
    secret = pyotp.random_base32(length=32)
    if row is None:
        row = AdminMfa(user_id=user.id)
        db.add(row)
    row.pending_secret_encrypted = _encrypt(secret)
    db.commit()
    uri = pyotp.TOTP(secret, interval=STEP_SECONDS).provisioning_uri(name=user.email, issuer_name=get_settings().mfa_issuer)
    # Complete standalone SVG (with xmlns, no XML declaration) so it works inline or as an <img>.
    buf = io.BytesIO()
    segno.make(uri, error="m").save(
        buf, kind="svg", xmldecl=False, svgns=True, nl=False,
        scale=5, border=2, dark="#2b1830", light="#ffffff", title="Authenticator set-up QR code",
    )
    svg = buf.getvalue().decode()
    return Enrollment(secret=secret, otpauth_uri=uri, qr_svg=svg)


def _match_step(secret: str, code: str, last_used_step: int | None, now: float | None = None) -> int | None:
    code = code.strip().replace(" ", "")
    if len(code) != 6 or not code.isdigit():
        return None
    totp = pyotp.TOTP(secret, interval=STEP_SECONDS)
    current = int((now if now is not None else time.time()) // STEP_SECONDS)
    for step in range(current - DRIFT_STEPS, current + DRIFT_STEPS + 1):
        if last_used_step is not None and step <= last_used_step:
            continue
        if hmac.compare_digest(totp.at(step * STEP_SECONDS), code):
            return step
    return None


def _new_recovery_codes(db: Session, user_id: uuid.UUID) -> list[str]:
    db.execute(delete(AdminRecoveryCode).where(AdminRecoveryCode.user_id == user_id))
    codes = ["-".join(secrets.token_hex(2) for _ in range(3)) for _ in range(RECOVERY_CODE_COUNT)]
    for code in codes:
        db.add(AdminRecoveryCode(user_id=user_id, code_hash=_hasher.hash(code)))
    return codes


def _mark_session(db: Session, token_hash: str) -> None:
    db.execute(update(UserSession).where(UserSession.token_hash == token_hash).values(mfa_verified_at=datetime.now(UTC)))


def _fail(db: Session, user: User, kind: str) -> None:
    admin_access_service.audit(
        db, action="mfa.verify_failed", target_type="user", target_id=str(user.id), actor=user, details={"method": kind}
    )
    db.commit()
    if not mfa_failure_limiter.hit(str(user.id), MAX_FAILURES):
        raise RateLimitedError("Too many attempts. Wait a few minutes and try again.")
    raise InvalidCodeError()


def _blocked(user: User) -> bool:
    """True when the account already used up its failed attempts in this window."""
    return mfa_failure_limiter.count(str(user.id)) >= MAX_FAILURES


def confirm_enrollment(db: Session, user: User, code: str, token_hash: str) -> list[str]:
    if _blocked(user):
        raise RateLimitedError("Too many attempts. Wait a few minutes and try again.")
    row = _row(db, user.id, lock=True)
    if row is None or row.secret_encrypted or not row.pending_secret_encrypted:
        db.rollback()
        raise ConflictError("There is no pending set-up to confirm.")
    secret = _decrypt(row.pending_secret_encrypted)
    step = _match_step(secret, code, None)
    if step is None:
        db.rollback()
        _fail(db, user, "enroll")
    row.secret_encrypted, row.pending_secret_encrypted = row.pending_secret_encrypted, None
    row.enabled_at = datetime.now(UTC)
    row.last_used_step = step
    codes = _new_recovery_codes(db, user.id)
    _mark_session(db, token_hash)
    admin_access_service.audit(db, action="mfa.enrolled", target_type="user", target_id=str(user.id), actor=user)
    db.commit()
    return codes


def verify(db: Session, user: User, token_hash: str, *, code: str | None, recovery_code: str | None) -> None:
    if _blocked(user):
        raise RateLimitedError("Too many attempts. Wait a few minutes and try again.")
    row = _row(db, user.id, lock=True)
    if row is None or not row.secret_encrypted:
        db.rollback()
        raise NotEnrolledError()
    if code is not None:
        step = _match_step(_decrypt(row.secret_encrypted), code, row.last_used_step)
        if step is None:
            db.rollback()
            _fail(db, user, "totp")
        row.last_used_step = step
        _mark_session(db, token_hash)
        db.commit()
        return
    candidate = (recovery_code or "").strip().lower()
    unused = db.scalars(
        select(AdminRecoveryCode).where(AdminRecoveryCode.user_id == user.id, AdminRecoveryCode.used_at.is_(None))
        .with_for_update()
    ).all()
    for rc in unused:
        try:
            if candidate and _hasher.verify(rc.code_hash, candidate):
                rc.used_at = datetime.now(UTC)
                _mark_session(db, token_hash)
                admin_access_service.audit(
                    db, action="mfa.recovery_code_used", target_type="user", target_id=str(user.id), actor=user,
                    details={"remaining": len(unused) - 1},
                )
                db.commit()
                return
        except (VerificationError, InvalidHashError):
            continue
    db.rollback()
    _fail(db, user, "recovery_code")


def regenerate_recovery_codes(db: Session, user: User, code: str) -> list[str]:
    if _blocked(user):
        raise RateLimitedError("Too many attempts. Wait a few minutes and try again.")
    row = _row(db, user.id, lock=True)
    if row is None or not row.secret_encrypted:
        db.rollback()
        raise NotEnrolledError()
    step = _match_step(_decrypt(row.secret_encrypted), code, row.last_used_step)
    if step is None:
        db.rollback()
        _fail(db, user, "regenerate")
    row.last_used_step = step
    codes = _new_recovery_codes(db, user.id)
    admin_access_service.audit(
        db, action="mfa.recovery_codes_regenerated", target_type="user", target_id=str(user.id), actor=user
    )
    db.commit()
    return codes


def reset(db: Session, user: User, *, actor: User | None) -> None:
    """Remove an enrolment (lost device). Signs every session of that account out of admin."""
    db.execute(delete(AdminMfa).where(AdminMfa.user_id == user.id))
    db.execute(delete(AdminRecoveryCode).where(AdminRecoveryCode.user_id == user.id))
    db.execute(update(UserSession).where(UserSession.user_id == user.id).values(mfa_verified_at=None))
    admin_access_service.audit(db, action="mfa.reset", target_type="user", target_id=str(user.id), actor=actor)
    db.commit()

"""Platform admin TOTP: enrolment, verification, replay, drift, recovery codes, limits, reset."""

import time
from typing import Any

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import AdminAuditEvent, AdminMfa, AdminRecoveryCode
from app.services import admin_access_service, admin_mfa_service

ADMIN = "/api/v1/admin"
MFA = f"{ADMIN}/mfa"
EMAIL = "couple-a@example.com"


@pytest.fixture
def admin_client(auth_client: TestClient, db: Session) -> TestClient:
    """User A as super admin, signed in, NOT yet through the TOTP check."""
    admin_access_service.grant(db, email=EMAIL, role="super_admin", actor=None)
    return auth_client


def _code(secret: str, offset_steps: int = 0) -> str:
    return pyotp.TOTP(secret).at(time.time() + offset_steps * 30)


def _enroll(client: TestClient) -> tuple[str, list[str]]:
    started = client.post(f"{MFA}/enroll")
    assert started.status_code == 200, started.text
    secret = started.json()["secret"]
    confirmed = client.post(f"{MFA}/enroll/confirm", json={"code": _code(secret)})
    assert confirmed.status_code == 200, confirmed.text
    return secret, confirmed.json()["recovery_codes"]


def _new_session(client: TestClient) -> None:
    """Sign in again: the new session has not passed the TOTP check."""
    client.cookies.clear()
    response = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": "correct-horse-1"})
    assert response.status_code == 200, response.text


def _actions(db: Session) -> list[str]:
    return [e.action for e in db.scalars(select(AdminAuditEvent).order_by(AdminAuditEvent.id))]


def test_admin_apis_need_mfa_and_say_whether_enrolled(admin_client: TestClient) -> None:
    for path in ("/me", "/metrics/overview", "/access/admins"):
        response = admin_client.get(ADMIN + path)
        assert response.status_code == 401, path
        assert response.json()["error"] == {
            "code": "mfa_required", "message": response.json()["error"]["message"], "details": {"enrolled": False}
        }
    assert admin_client.get(f"{MFA}/status").json() == {"enrolled": False, "verified": False, "recovery_codes_remaining": 0}


def test_mfa_endpoints_still_require_an_admin(auth_client: TestClient) -> None:
    from app.main import app

    with TestClient(app, base_url="http://testserver") as signed_out:
        assert signed_out.get(f"{MFA}/status").status_code == 401
    response = auth_client.post(f"{MFA}/enroll")
    assert response.status_code == 403 and response.json()["error"]["code"] == "admin_required"


def test_enrolment_flow(admin_client: TestClient, db: Session) -> None:
    started = admin_client.post(f"{MFA}/enroll")
    body = started.json()
    assert started.headers["cache-control"] == "no-store"
    assert body["otpauth_uri"].startswith("otpauth://totp/") and "secret=" + body["secret"] in body["otpauth_uri"]
    assert body["qr_svg"].startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in body["qr_svg"]
    # A wrong code does not enrol.
    wrong = admin_client.post(f"{MFA}/enroll/confirm", json={"code": "000000"})
    assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "invalid_code"
    # Starting again replaces the pending secret; the old one no longer confirms.
    secret = admin_client.post(f"{MFA}/enroll").json()["secret"]
    assert secret != body["secret"]
    assert admin_client.post(f"{MFA}/enroll/confirm", json={"code": _code(body["secret"])}).status_code == 422
    confirmed = admin_client.post(f"{MFA}/enroll/confirm", json={"code": _code(secret)})
    codes = confirmed.json()["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10
    # This session is now verified.
    assert admin_client.get(f"{ADMIN}/me").status_code == 200
    assert admin_client.get(f"{MFA}/status").json() == {"enrolled": True, "verified": True, "recovery_codes_remaining": 10}
    assert admin_client.post(f"{MFA}/enroll").status_code == 409
    assert "mfa.enrolled" in _actions(db) and "mfa.verify_failed" in _actions(db)


def test_secrets_and_recovery_codes_are_not_stored_in_clear(admin_client: TestClient, db: Session) -> None:
    secret, codes = _enroll(admin_client)
    row = db.scalar(select(AdminMfa))
    assert row is not None and row.secret_encrypted and secret not in row.secret_encrypted
    assert row.pending_secret_encrypted is None
    hashes = db.scalars(select(AdminRecoveryCode.code_hash)).all()
    assert len(hashes) == 10 and not set(codes) & set(hashes) and all(h.startswith("$argon2") for h in hashes)
    audit = " ".join(str(e.details) for e in db.scalars(select(AdminAuditEvent)))
    assert secret not in audit and not any(c in audit for c in codes)


def test_new_session_must_verify_and_codes_cannot_be_replayed(admin_client: TestClient, db: Session) -> None:
    secret, _ = _enroll(admin_client)
    _new_session(admin_client)
    gated = admin_client.get(f"{ADMIN}/me")
    assert gated.status_code == 401 and gated.json()["error"]["details"] == {"enrolled": True}
    # The code used for enrolment (same 30-second step) is not accepted again.
    assert admin_client.post(f"{MFA}/verify", json={"code": _code(secret)}).status_code == 422
    assert admin_client.post(f"{MFA}/verify", json={"code": _code(secret, 1)}).status_code == 204
    assert admin_client.get(f"{ADMIN}/me").status_code == 200
    # ...and that one cannot be replayed in another session either.
    _new_session(admin_client)
    assert admin_client.post(f"{MFA}/verify", json={"code": _code(secret, 1)}).status_code == 422


def test_clock_drift_window() -> None:
    secret = pyotp.random_base32()
    now = 1_800_000_000.0
    step = int(now // 30)
    totp = pyotp.TOTP(secret)
    assert admin_mfa_service._match_step(secret, totp.at(now - 30), None, now) == step - 1
    assert admin_mfa_service._match_step(secret, totp.at(now + 30), None, now) == step + 1
    assert admin_mfa_service._match_step(secret, totp.at(now - 60), None, now) is None
    assert admin_mfa_service._match_step(secret, totp.at(now + 60), None, now) is None
    assert admin_mfa_service._match_step(secret, totp.at(now), step, now) is None  # already used
    assert admin_mfa_service._match_step(secret, "12345", None, now) is None
    assert admin_mfa_service._match_step(secret, "abcdef", None, now) is None


def test_recovery_code_works_once(admin_client: TestClient, db: Session) -> None:
    _, codes = _enroll(admin_client)
    _new_session(admin_client)
    assert admin_client.post(f"{MFA}/verify", json={"recovery_code": codes[0].upper()}).status_code == 204
    assert admin_client.get(f"{ADMIN}/me").status_code == 200
    assert admin_client.get(f"{MFA}/status").json()["recovery_codes_remaining"] == 9
    _new_session(admin_client)
    assert admin_client.post(f"{MFA}/verify", json={"recovery_code": codes[0]}).status_code == 422
    assert "mfa.recovery_code_used" in _actions(db)


def test_verify_body_needs_exactly_one_method(admin_client: TestClient) -> None:
    _enroll(admin_client)
    assert admin_client.post(f"{MFA}/verify", json={}).status_code == 422
    assert admin_client.post(f"{MFA}/verify", json={"code": "123456", "recovery_code": "aaaa-bbbb-cccc"}).status_code == 422


def test_verify_before_enrolment_is_a_conflict(admin_client: TestClient) -> None:
    response = admin_client.post(f"{MFA}/verify", json={"code": "123456"})
    assert response.status_code == 409 and response.json()["error"]["code"] == "not_enrolled"


def test_failed_attempts_are_rate_limited_per_account(admin_client: TestClient, db: Session) -> None:
    secret, _ = _enroll(admin_client)
    _new_session(admin_client)
    statuses = [admin_client.post(f"{MFA}/verify", json={"code": "000000"}).status_code for _ in range(6)]
    assert statuses == [422] * 5 + [429]  # 5 wrong attempts per account per 5 minutes
    # Even a correct code is refused until the window passes.
    assert admin_client.post(f"{MFA}/verify", json={"code": _code(secret, 1)}).status_code == 429
    assert _actions(db).count("mfa.verify_failed") >= 5


def test_regenerating_recovery_codes_needs_a_verified_session_and_a_code(admin_client: TestClient) -> None:
    secret, old = _enroll(admin_client)
    assert admin_client.post(f"{MFA}/recovery-codes", json={"code": "000000"}).status_code == 422
    fresh = admin_client.post(f"{MFA}/recovery-codes", json={"code": _code(secret, 1)})
    assert fresh.status_code == 200 and not set(fresh.json()["recovery_codes"]) & set(old)
    _new_session(admin_client)
    gated = admin_client.post(f"{MFA}/recovery-codes", json={"code": _code(secret, -1)})
    assert gated.status_code == 401 and gated.json()["error"]["code"] == "mfa_required"
    assert admin_client.post(f"{MFA}/verify", json={"recovery_code": old[1]}).status_code == 422


def test_cli_reset_removes_enrolment_and_signs_out_of_admin(
    admin_client: TestClient, db: Session, engine: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import cli

    _enroll(admin_client)
    assert admin_client.get(f"{ADMIN}/me").status_code == 200
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=engine, expire_on_commit=False))
    assert cli.main(["admin", "reset-mfa", "--email", EMAIL]) == 0
    assert cli.main(["admin", "reset-mfa", "--email", "missing@example.com"]) == 1
    db.expire_all()
    gated = admin_client.get(f"{ADMIN}/me")
    assert gated.status_code == 401 and gated.json()["error"]["details"] == {"enrolled": False}
    assert db.scalar(select(AdminRecoveryCode)) is None
    event = db.scalar(select(AdminAuditEvent).where(AdminAuditEvent.action == "mfa.reset"))
    assert event is not None and event.actor_label == "cli"


def test_mfa_can_be_switched_off_outside_production(admin_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "admin_mfa_required", False)
    assert admin_client.get(f"{ADMIN}/me").status_code == 200


def test_missing_key_fails_closed(admin_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "mfa_encryption_key", None)
    response = admin_client.post(f"{MFA}/enroll")
    assert response.status_code == 503 and response.json()["error"]["code"] == "mfa_not_configured"
    assert admin_client.get(f"{ADMIN}/me").status_code == 401

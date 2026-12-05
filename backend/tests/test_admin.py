"""Platform admin: authorization, roles, audit trail, metric definitions, lists, privacy."""

import json
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.request_metrics import RequestMetricsRecorder, route_group
from app.main import app
from app.models import (
    AdminAuditEvent,
    AdminMfa,
    InstrumentationMarker,
    Invitation,
    InvitationRsvpResponse,
    PageViewCount,
    ProductEvent,
    User,
    UserSession,
)
from app.services import admin_access_service, admin_metrics_service, admin_mfa_service, ops_service
from tests.conftest import _register_and_login
from tests.invitation_helpers import INV, PUBLIC_INV, create_invitation, make_publishable, publish

ADMIN = "/api/v1/admin"
HAS_CHECKIN = hasattr(InvitationRsvpResponse, "checked_in_people")
GUEST = {"name": "Zelda Guestname", "attendance": "attending", "partySize": 3,
         "email": "zelda.guest@example.org", "phone": "+62811999888", "message": "Secret congratulations"}

ALL_GET_ENDPOINTS = [
    "/me", "/metrics/overview", "/metrics/traffic", "/metrics/growth", "/metrics/events", "/templates",
    "/users", "/invitations", "/operations", "/access/admins", "/access/audit",
]


def _grant(db: Session, email: str, role: str, *, mfa: bool = True) -> None:
    """Grant a role; by default also enrol TOTP and mark that account's sessions verified,
    standing in for the sign-in check (the MFA flow itself is tested in test_admin_mfa.py)."""
    admin_access_service.grant(db, email=email, role=role, actor=None)
    if mfa:
        _mfa(db, email)


def _mfa(db: Session, email: str) -> None:
    """Enrol TOTP for `email` and mark its current sessions as having passed the check."""
    user = db.scalar(select(User).where(User.email == email))
    assert user is not None
    db.merge(AdminMfa(user_id=user.id, secret_encrypted=admin_mfa_service._encrypt(pyotp.random_base32()),
                      enabled_at=datetime.now(UTC)))
    db.execute(update(UserSession).where(UserSession.user_id == user.id).values(mfa_verified_at=datetime.now(UTC)))
    db.commit()


def _mark(db: Session, started_at: datetime, *keys: str) -> None:
    for key in keys or ("product_events", "page_views", "request_metrics"):
        db.merge(InstrumentationMarker(key=key, started_at=started_at))
    db.commit()


def _metric(body: list[dict[str, Any]], key: str) -> dict[str, Any]:
    return next(m for m in body if m["key"] == key)


@pytest.fixture
def admin_client(auth_client: TestClient, db: Session) -> TestClient:
    """User A (couple-a@example.com) as super admin."""
    _grant(db, "couple-a@example.com", "super_admin")
    return auth_client


def _published_with_reply(client: TestClient, guest_client: TestClient) -> dict[str, str]:
    iid = create_invitation(client, "birthday", themeId="temuvibe-elegant", title="Admin test party")["id"]
    make_publishable(client, iid)
    slug = publish(client, iid)["slug"]
    response = guest_client.post(f"{PUBLIC_INV}/{slug}/rsvp", json=GUEST)
    assert response.status_code == 201, response.text
    return {"id": iid, "slug": slug}


# --- Authorization ------------------------------------------------------------------------


def test_signed_out_gets_401_everywhere(client: TestClient) -> None:
    for path in ALL_GET_ENDPOINTS:
        assert client.get(ADMIN + path).status_code == 401, path


def test_organizer_without_role_is_denied_every_admin_api(auth_client: TestClient) -> None:
    for path in ALL_GET_ENDPOINTS + ["/users/" + str(uuid.uuid4()), "/invitations/" + str(uuid.uuid4())]:
        response = auth_client.get(ADMIN + path)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "admin_required"
        assert "metrics" not in response.json()
    assert auth_client.post(f"{ADMIN}/access/grants", json={"email": "couple-a@example.com", "role": "super_admin"}).status_code == 403
    assert auth_client.delete(f"{ADMIN}/access/grants/{uuid.uuid4()}/support").status_code == 403


@pytest.mark.parametrize(("role", "allowed"), [
    ("support", {"/me", "/metrics/overview", "/metrics/traffic", "/metrics/growth", "/metrics/events", "/templates", "/users", "/invitations"}),
    ("content", {"/me", "/metrics/overview", "/metrics/traffic", "/metrics/growth", "/metrics/events", "/templates"}),
    ("operations", {"/me", "/metrics/overview", "/metrics/traffic", "/metrics/growth", "/metrics/events", "/templates", "/operations"}),
    ("super_admin", set(ALL_GET_ENDPOINTS)),
])
def test_role_permission_matrix(auth_client: TestClient, db: Session, role: str, allowed: set[str]) -> None:
    _grant(db, "couple-a@example.com", role)
    for path in ALL_GET_ENDPOINTS:
        response = auth_client.get(ADMIN + path)
        if path in allowed:
            assert response.status_code == 200, (role, path, response.text)
        else:
            assert response.status_code == 403, (role, path)
            assert response.json()["error"]["code"] == "permission_denied"


def test_me_lists_roles_and_permissions(admin_client: TestClient, db: Session) -> None:
    _grant(db, "couple-a@example.com", "support")
    body = admin_client.get(f"{ADMIN}/me").json()
    assert body["roles"] == ["super_admin", "support"]
    assert "access:manage" in body["permissions"]
    assert body["user"]["email"] == "couple-a@example.com"


def test_overview_hides_needs_attention_without_operations_permission(auth_client: TestClient, db: Session) -> None:
    _grant(db, "couple-a@example.com", "support")
    assert auth_client.get(f"{ADMIN}/metrics/overview").json()["needs_attention"] is None
    _grant(db, "couple-a@example.com", "operations")
    items = auth_client.get(f"{ADMIN}/metrics/overview").json()["needs_attention"]
    keys = {i["key"] for i in items}
    assert {"database", "backup", "restore_test", "availability", "rsvp_submit_server_errors"} <= keys
    assert next(i for i in items if i["key"] == "backup")["severity"] == "unmonitored"


def test_old_session_must_sign_in_again(admin_client: TestClient, db: Session) -> None:
    db.execute(update(UserSession).values(created_at=datetime.now(UTC) - timedelta(hours=13)))
    db.commit()
    response = admin_client.get(f"{ADMIN}/me")
    assert response.status_code == 401 and response.json()["error"]["code"] == "reauth_required"
    # The organizer app keeps working with the same session.
    assert admin_client.get("/api/v1/users/me").status_code == 200


def test_inactive_admin_is_signed_out(admin_client: TestClient, db: Session) -> None:
    db.execute(update(User).where(User.email == "couple-a@example.com").values(is_active=False))
    db.commit()
    assert admin_client.get(f"{ADMIN}/me").status_code == 401


def test_cross_origin_admin_write_is_rejected(admin_client: TestClient) -> None:
    response = admin_client.post(
        f"{ADMIN}/access/grants", json={"email": "couple-a@example.com", "role": "support"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_admin_responses_are_not_cached(admin_client: TestClient) -> None:
    assert "no-store" in admin_client.get(f"{ADMIN}/metrics/overview").headers.get("cache-control", "")


# --- Access management and audit ----------------------------------------------------------


def test_grant_and_revoke_roles_are_audited(admin_client: TestClient, other_client: TestClient, db: Session) -> None:
    response = admin_client.post(f"{ADMIN}/access/grants", json={"email": "Couple-B@example.com", "role": "support"})
    assert response.status_code == 201, response.text
    entry = response.json()
    assert entry["email"] == "couple-b@example.com" and [r["role"] for r in entry["roles"]] == ["support"]
    assert entry["roles"][0]["granted_by_email"] == "couple-a@example.com"
    gated = other_client.get(f"{ADMIN}/users")
    assert gated.status_code == 401 and gated.json()["error"]["code"] == "mfa_required"
    assert gated.json()["error"]["details"] == {"enrolled": False}
    _mfa(db, "couple-b@example.com")
    assert other_client.get(f"{ADMIN}/users").status_code == 200

    assert admin_client.post(f"{ADMIN}/access/grants", json={"email": "couple-b@example.com", "role": "support"}).status_code == 409
    assert admin_client.post(f"{ADMIN}/access/grants", json={"email": "nobody@example.com", "role": "support"}).status_code == 404
    assert admin_client.post(f"{ADMIN}/access/grants", json={"email": "couple-b@example.com", "role": "owner"}).status_code == 422

    b_id = entry["user_id"]
    assert admin_client.delete(f"{ADMIN}/access/grants/{b_id}/support").status_code == 204
    assert other_client.get(f"{ADMIN}/users").status_code == 403
    assert admin_client.delete(f"{ADMIN}/access/grants/{b_id}/support").status_code == 404

    events = db.scalars(select(AdminAuditEvent).order_by(AdminAuditEvent.id)).all()
    actions = [(e.action, e.target_id, e.details, e.actor_label) for e in events]
    assert ("role.granted", b_id, {"role": "support"}, "admin") in actions
    assert ("role.revoked", b_id, {"role": "support"}, "admin") in actions
    log = admin_client.get(f"{ADMIN}/access/audit").json()
    assert log["total"] == len(events) and log["items"][0]["action"] == "role.revoked"
    assert log["items"][0]["actor_email"] == "couple-a@example.com"


def test_support_cannot_grant_roles(auth_client: TestClient, other_client: TestClient, db: Session) -> None:
    _grant(db, "couple-a@example.com", "support")
    response = auth_client.post(f"{ADMIN}/access/grants", json={"email": "couple-a@example.com", "role": "super_admin"})
    assert response.status_code == 403
    assert admin_access_service.roles_of(db, db.scalar(select(User.id).where(User.email == "couple-a@example.com"))) == {"support"}


def test_last_super_admin_cannot_be_removed(admin_client: TestClient, other_client: TestClient, db: Session) -> None:
    a_id = admin_client.get(f"{ADMIN}/me").json()["user"]["id"]
    response = admin_client.delete(f"{ADMIN}/access/grants/{a_id}/super_admin")
    assert response.status_code == 409 and response.json()["error"]["code"] == "last_super_admin"
    _grant(db, "couple-b@example.com", "super_admin")
    assert admin_client.delete(f"{ADMIN}/access/grants/{a_id}/super_admin").status_code == 204
    assert admin_client.get(f"{ADMIN}/me").status_code == 403


def test_cli_grant_provisions_first_admin(client: TestClient, db: Session, engine: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from app import cli

    _register_and_login(client, "first-admin@example.com", "First Admin")
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=engine, expire_on_commit=False))
    assert cli.main(["admin", "grant", "--email", "First-Admin@example.com", "--role", "super_admin"]) == 0
    assert cli.main(["admin", "grant", "--email", "missing@example.com", "--role", "support"]) == 1
    db.expire_all()
    assert client.get(f"{ADMIN}/me").json()["error"]["code"] == "mfa_required"
    _mfa(db, "first-admin@example.com")
    assert client.get(f"{ADMIN}/me").json()["roles"] == ["super_admin"]
    event = db.scalar(select(AdminAuditEvent).where(AdminAuditEvent.action == "role.granted"))
    assert event is not None and event.actor_label == "cli" and event.actor_user_id is None


def test_registration_never_grants_admin(client: TestClient, db: Session) -> None:
    _register_and_login(client, "admin@admin.com", "admin")
    assert client.get(f"{ADMIN}/me").status_code == 403


# --- Lists, detail views, privacy ---------------------------------------------------------


def test_detail_views_are_audited_without_personal_data(admin_client: TestClient, client: TestClient, db: Session) -> None:
    with TestClient(app, base_url="http://testserver") as guest:
        inv = _published_with_reply(admin_client, guest)
    user_id = admin_client.get(f"{ADMIN}/me").json()["user"]["id"]
    assert admin_client.get(f"{ADMIN}/users/{user_id}").status_code == 200
    assert admin_client.get(f"{ADMIN}/invitations/{inv['id']}").status_code == 200
    assert admin_client.get(f"{ADMIN}/invitations/not-a-uuid").status_code == 404
    assert admin_client.get(f"{ADMIN}/users/{uuid.uuid4()}").status_code == 404
    events = db.scalars(select(AdminAuditEvent)).all()
    assert {(e.action, e.target_id) for e in events} >= {("user.viewed", user_id), ("invitation.viewed", inv["id"])}
    dumped = json.dumps([e.details for e in events])
    assert "@" not in dumped and "Zelda" not in dumped


def test_admin_apis_never_expose_guest_data(admin_client: TestClient, db: Session) -> None:
    with TestClient(app, base_url="http://testserver") as guest:
        inv = _published_with_reply(admin_client, guest)
    user_id = admin_client.get(f"{ADMIN}/me").json()["user"]["id"]
    paths = ALL_GET_ENDPOINTS + [f"/users/{user_id}", f"/invitations/{inv['id']}", "/invitations?q=admin"]
    for path in paths:
        body = admin_client.get(ADMIN + path).text
        for secret in (GUEST["name"], GUEST["email"], GUEST["phone"], GUEST["message"], "Jl. Merdeka"):
            assert secret not in body, (path, secret)
    detail = admin_client.get(f"{ADMIN}/invitations/{inv['id']}").json()
    assert detail["rsvp"] == {"responses": 1, "attending": 1, "declined": 0, "expected_people": 3, "checked_in_people": 0 if HAS_CHECKIN else None}
    assert "venue_name" not in detail["sessions"][0] and "address" not in detail["sessions"][0]


def test_user_list_search_filter_and_pagination(admin_client: TestClient, db: Session) -> None:
    for i in range(4):
        with TestClient(app, base_url="http://testserver") as c:
            _register_and_login(c, f"organizer{i}@example.com", f"Organizer {i}")
    page1 = admin_client.get(f"{ADMIN}/users?page_size=2").json()
    page3 = admin_client.get(f"{ADMIN}/users?page_size=2&page=3").json()
    page4 = admin_client.get(f"{ADMIN}/users?page_size=2&page=4").json()
    assert page1["total"] == 5 and len(page1["items"]) == 2 and len(page3["items"]) == 1 and page4["items"] == []
    found = admin_client.get(f"{ADMIN}/users?q=ORGANIZER2").json()
    assert [u["email"] for u in found["items"]] == ["organizer2@example.com"]
    assert admin_client.get(f"{ADMIN}/users", params={"q": "%"}).json()["total"] == 0  # LIKE wildcards escaped
    db.execute(update(User).where(User.email == "organizer3@example.com").values(is_active=False))
    db.commit()
    inactive = admin_client.get(f"{ADMIN}/users?status=inactive").json()
    assert [u["email"] for u in inactive["items"]] == ["organizer3@example.com"]
    assert admin_client.get(f"{ADMIN}/users?page_size=500").status_code == 422
    me = next(u for u in page1["items"] + admin_client.get(f"{ADMIN}/users?q=couple-a").json()["items"]
              if u["email"] == "couple-a@example.com")
    assert me["roles"] == ["super_admin"]


def test_invitation_list_filters(admin_client: TestClient, other_client: TestClient) -> None:
    wedding = create_invitation(other_client, "wedding_ceremony", title="Budi & Sari")["id"]
    create_invitation(admin_client, "seminar", title="Tech talk")
    items = admin_client.get(f"{ADMIN}/invitations").json()
    assert items["total"] == 2
    assert [i["id"] for i in admin_client.get(f"{ADMIN}/invitations?q=couple-b").json()["items"]] == [wedding]
    assert [i["id"] for i in admin_client.get(f"{ADMIN}/invitations?category=wedding").json()["items"]] == [wedding]
    assert admin_client.get(f"{ADMIN}/invitations?variant=nonsense").json()["total"] == 0
    assert admin_client.get(f"{ADMIN}/invitations?status=published").json()["total"] == 0
    event = other_client.get(f"{INV}/{wedding}/events").json()[0]
    other_client.put(f"{INV}/{wedding}/events/{event['id']}", json={"type": event["type"], "title": "Akad", "date": "2027-03-10"})
    assert admin_client.get(f"{ADMIN}/invitations?event_from=2027-03-01&event_to=2027-03-31").json()["total"] == 1
    assert admin_client.get(f"{ADMIN}/invitations?event_from=2027-04-01").json()["total"] == 0
    row = admin_client.get(f"{ADMIN}/invitations?q=budi").json()["items"][0]
    assert row["owner"]["email"] == "couple-b@example.com" and row["first_event_date"] == "2027-03-10"


# --- Metric definitions and date boundaries -----------------------------------------------


def test_period_boundaries_follow_the_time_zone(admin_client: TestClient, db: Session) -> None:
    # Jakarta is UTC+7: 31 Jan 23:59:59 local = 16:59:59 UTC; 1 Feb 00:00 local = 17:00 UTC.
    with TestClient(app, base_url="http://testserver") as c:
        _register_and_login(c, "inside@example.com", "Inside")
        _register_and_login(c, "outside@example.com", "Outside")
    db.execute(update(User).values(created_at=datetime(2026, 6, 1, tzinfo=UTC)))
    db.execute(update(User).where(User.email == "inside@example.com").values(created_at=datetime(2026, 1, 31, 16, 59, 59, tzinfo=UTC)))
    db.execute(update(User).where(User.email == "outside@example.com").values(created_at=datetime(2026, 1, 31, 17, 0, tzinfo=UTC)))
    db.commit()
    jan = admin_client.get(f"{ADMIN}/metrics/overview?from=2026-01-01&to=2026-01-31").json()
    assert jan["period"]["timezone"] == "Asia/Jakarta"
    assert jan["period"]["start_utc"].startswith("2025-12-31T17:00:00")
    assert _metric(jan["metrics"], "new_accounts") == {"key": "new_accounts", "kind": "period", "unit": "accounts", "status": "ok", "value": 1}
    utc = admin_client.get(f"{ADMIN}/metrics/overview?from=2026-01-01&to=2026-01-31&tz=UTC").json()
    assert _metric(utc["metrics"], "new_accounts")["value"] == 2


@pytest.mark.parametrize("query", [
    "from=2026-02-01&to=2026-01-01", "from=2024-01-01&to=2026-01-01", "tz=Mars/Base", "to=2099-01-01", "from=nope",
    "tz=localtime", "from=0001-01-01&to=0001-01-02", "to=0001-01-02",
])
def test_invalid_periods_are_rejected(admin_client: TestClient, query: str) -> None:
    response = admin_client.get(f"{ADMIN}/metrics/overview?{query}")
    assert response.status_code == 422 and response.json()["error"]["code"] == "validation_error"


def test_untracked_metrics_are_unavailable_not_zero(admin_client: TestClient, db: Session) -> None:
    # No instrumentation markers (the test database is truncated): nothing tracked yet.
    body = admin_client.get(f"{ADMIN}/metrics/overview").json()
    for key in ("first_time_publishers", "site_page_views", "invitation_page_views"):
        m = _metric(body["metrics"], key)
        assert m["status"] == "unavailable" and m["value"] is None and m["reason"] == "not_tracked", key
    started = datetime(2026, 11, 20, 3, 0, tzinfo=UTC)
    _mark(db, started)
    before = admin_client.get(f"{ADMIN}/metrics/overview?from=2026-11-01&to=2026-11-30").json()
    m = _metric(before["metrics"], "site_page_views")
    assert (m["status"], m["reason"], m["value"]) == ("unavailable", "not_tracked_before", None)
    assert m["since"].startswith("2026-11-20T03:00:00")
    after = admin_client.get(f"{ADMIN}/metrics/overview?from=2026-11-20&to=2026-11-30").json()
    assert _metric(after["metrics"], "site_page_views") | {"since": None} == {
        "key": "site_page_views", "kind": "period", "unit": "views", "status": "ok", "value": 0, "since": None}
    traffic = admin_client.get(f"{ADMIN}/metrics/traffic?from=2026-11-01&to=2026-11-30").json()
    assert traffic["website"]["series"] == [] and traffic["invitations"]["sources"] == []
    unique = _metric(traffic["invitations"]["metrics"], "unique_visitors")
    assert unique["status"] == "unavailable" and unique["reason"] == "not_tracked"


def test_event_activity_definitions(admin_client: TestClient, db: Session) -> None:
    with TestClient(app, base_url="http://testserver") as guest:
        inv = _published_with_reply(admin_client, guest)
        guest.cookies.clear()
        assert guest.post(f"{PUBLIC_INV}/{inv['slug']}/rsvp", json={"name": "Declined Person", "attendance": "not_attending", "partySize": 0}).status_code == 201
    create_invitation(admin_client, "seminar")
    if HAS_CHECKIN:
        db.execute(text("UPDATE invitation_rsvp_responses SET checked_in_people = 2 WHERE attendance = 'attending'"))
        db.commit()
    body = admin_client.get(f"{ADMIN}/metrics/events").json()
    m = {x["key"]: x for x in body["metrics"]}
    assert m["rsvp_responses"]["value"] == 2 and m["rsvp_responses"]["unit"] == "responses"
    assert m["rsvp_attending_responses"]["value"] == 1 and m["rsvp_declined_responses"]["value"] == 1
    assert m["expected_people"]["value"] == 3 and m["expected_people"]["unit"] == "people"
    if HAS_CHECKIN:
        assert m["checked_in_people"] == {"key": "checked_in_people", "kind": "snapshot", "unit": "people", "status": "ok", "value": 2}
    else:  # this branch has no RSVP check-in: reported as unsupported, never as 0
        assert m["checked_in_people"]["status"] == "unavailable" and m["checked_in_people"]["reason"] == "not_supported"
    assert m["guest_nonresponse"]["status"] == "unavailable" and m["guest_nonresponse"]["reason"] == "not_supported"
    assert m["published_now"]["value"] == 1 and m["published_now"]["kind"] == "snapshot"
    assert {b["key"]: b["value"] for b in body["created_by_category"]} == {"wedding": 0, "celebration": 1, "gathering": 0, "corporate": 1}
    assert {b["key"]: b["value"] for b in body["drafts_by_age"]} == {"lt_7d": 1, "d7_30": 0, "d30_90": 0, "gt_90d": 0}
    assert body["templates"] == {"selected_now": 1, "published_now": 1}


def test_first_time_publishers_and_cohort_funnel(admin_client: TestClient, other_client: TestClient, db: Session) -> None:
    now = datetime.now(UTC)
    _mark(db, now - timedelta(days=100))
    # Both users registered 45 days ago (inside the default cohort: 60..31 days ago).
    registered = now - timedelta(days=45)
    db.execute(update(User).values(created_at=registered))
    db.commit()
    iid = create_invitation(admin_client, "birthday", themeId="temuvibe-elegant")["id"]
    make_publishable(admin_client, iid)
    publish(admin_client, iid)
    create_invitation(other_client, "seminar")  # created, no template, never published
    # Move A's journey into the observation window: created +1 day, published +4 days.
    a_id = db.scalar(select(User.id).where(User.email == "couple-a@example.com"))
    b_id = db.scalar(select(User.id).where(User.email == "couple-b@example.com"))
    db.execute(update(ProductEvent).where(ProductEvent.user_id.in_([a_id, b_id]), ProductEvent.event != "invitation_published")
               .values(occurred_at=registered + timedelta(days=1)))
    db.execute(update(ProductEvent).where(ProductEvent.event == "invitation_published").values(occurred_at=registered + timedelta(days=4)))
    db.commit()

    body = admin_client.get(f"{ADMIN}/metrics/growth?from={(now - timedelta(days=60)).date()}&tz=UTC").json()
    assert _metric(body["metrics"], "first_time_publishers")["value"] == 1
    cohort = body["cohort"]
    assert cohort["status"] == "ok" and cohort["window_days"] == 30 and cohort["registered"] == 2
    steps = {s["key"]: (s["users"], s["rate"]) for s in cohort["steps"]}
    assert steps == {"registered": (2, 1.0), "invitation_created": (2, 1.0), "template_selected": (1, 0.5), "first_published": (1, 0.5)}
    assert cohort["median_days_to_first_publish"] == 4.0

    # A publish after the 30-day window does not count for the cohort.
    db.execute(update(ProductEvent).where(ProductEvent.event == "invitation_published").values(occurred_at=registered + timedelta(days=31)))
    db.commit()
    late = admin_client.get(f"{ADMIN}/metrics/growth?tz=UTC").json()["cohort"]
    assert {s["key"]: s["users"] for s in late["steps"]}["first_published"] == 0

    # A cohort whose observation window is still open is partial; one before tracking is unavailable.
    recent = admin_client.get(f"{ADMIN}/metrics/growth?cohort_from={(now - timedelta(days=10)).date()}&cohort_to={now.date()}&tz=UTC").json()["cohort"]
    assert recent["status"] == "partial" and recent["reason"] == "observation_open"
    old = admin_client.get(f"{ADMIN}/metrics/growth?cohort_from={(now - timedelta(days=200)).date()}&cohort_to={(now - timedelta(days=150)).date()}&tz=UTC").json()["cohort"]
    assert old["status"] == "unavailable" and old["reason"] == "not_tracked_before" and old["registered"] is None


def test_users_registered_before_tracking_are_not_first_time_publishers(admin_client: TestClient, db: Session) -> None:
    db.execute(update(User).values(created_at=datetime.now(UTC) - timedelta(days=400)))
    db.commit()
    _mark(db, datetime.now(UTC) - timedelta(days=5))
    iid = create_invitation(admin_client, "birthday", themeId="temuvibe-elegant")["id"]
    make_publishable(admin_client, iid)
    publish(admin_client, iid)
    body = admin_client.get(f"{ADMIN}/metrics/overview?from={(datetime.now(UTC) - timedelta(days=2)).date()}").json()
    assert _metric(body["metrics"], "first_time_publishers")["value"] == 0  # may have published before tracking


def test_product_events_hold_no_personal_data(admin_client: TestClient, db: Session) -> None:
    iid = create_invitation(admin_client, "birthday", themeId="temuvibe-elegant", title="Ulang Tahun Rahasia")["id"]
    make_publishable(admin_client, iid)
    publish(admin_client, iid)
    events = db.scalars(select(ProductEvent)).all()
    assert {e.event for e in events} == {"account_registered", "invitation_created", "template_selected", "invitation_published"}
    dumped = json.dumps([e.properties for e in events])
    assert "Rahasia" not in dumped and "@" not in dumped
    assert set().union(*(e.properties for e in events)) <= {"category", "variant", "theme_id", "first"}


def test_templates_report_snapshot_and_tracked_usage(admin_client: TestClient, db: Session) -> None:
    _mark(db, datetime.now(UTC) - timedelta(days=40))
    iid = create_invitation(admin_client, "birthday", themeId="temuvibe-elegant")["id"]
    make_publishable(admin_client, iid)
    publish(admin_client, iid)
    create_invitation(admin_client, "birthday", themeId="temuvibe-festive")
    items = {t["id"]: t for t in admin_client.get(f"{ADMIN}/templates").json()["items"]}
    elegant = items["temuvibe-elegant"]
    assert (elegant["family"], elegant["selectable"], elegant["selected_now"], elegant["published_now"]) == ("temuvibe", True, 1, 1)
    assert elegant["selected_in_period"]["value"] == 1 and elegant["published_in_period"]["value"] == 1
    assert items["temuvibe-festive"]["published_now"] == 0
    assert all("availability" not in t for t in items.values())


# --- Page-view beacon ---------------------------------------------------------------------

BROWSER_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"


def _beacon(client: TestClient, body: dict[str, Any], ua: str = BROWSER_UA, **headers: str) -> int:
    return client.post("/api/v1/public/pageviews", json=body, headers={"User-Agent": ua, **headers}).status_code


def test_beacon_counts_human_views_by_source(client: TestClient, db: Session) -> None:
    assert _beacon(client, {"surface": "home"}) == 204
    assert _beacon(client, {"surface": "home", "referrer_host": "www.google.com"}) == 204
    assert _beacon(client, {"surface": "gallery", "referrer_host": "l.instagram.com"}) == 204
    assert _beacon(client, {"surface": "gallery", "referrer_host": "testserver"}) == 204
    rows = {(r.surface, r.source): r.views for r in db.scalars(select(PageViewCount))}
    assert rows == {("home", "direct"): 1, ("home", "search"): 1, ("gallery", "social"): 1, ("gallery", "internal"): 1}


@pytest.mark.parametrize("ua", [
    "WhatsApp/2.23.20.0 A", "facebookexternalhit/1.1", "TelegramBot (like TwitterBot)", "Googlebot/2.1",
    "Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/120.0", "Slackbot-LinkExpanding 1.0", "curl/8.4.0", "",
])
def test_beacon_ignores_bots_and_link_previews(client: TestClient, db: Session, ua: str) -> None:
    assert _beacon(client, {"surface": "home"}, ua=ua) == 204
    assert db.scalars(select(PageViewCount)).all() == []


def test_beacon_ignores_prefetch_and_unpublished_or_personalised_slugs(admin_client: TestClient, client: TestClient, db: Session) -> None:
    assert _beacon(client, {"surface": "home"}, **{"Sec-Purpose": "prefetch;prerender"}) == 204
    draft = create_invitation(admin_client, "birthday")
    with TestClient(app, base_url="http://testserver") as guest:
        inv = _published_with_reply(admin_client, guest)
        assert _beacon(guest, {"surface": "invitation", "slug": "no-such-slug"}) == 204
        assert _beacon(guest, {"surface": "invitation"}) == 204
        assert _beacon(guest, {"surface": "invitation", "slug": f"{inv['slug']}?to=Zelda"}) == 204
        assert _beacon(guest, {"surface": "invitation", "slug": inv["slug"], "to": "Zelda", "referrer_host": "wa.me"}) == 204
    assert draft["status"] == "draft"
    rows = db.scalars(select(PageViewCount)).all()
    assert [(r.surface, r.path_key, r.source, r.views) for r in rows] == [("invitation", inv["id"], "messaging", 1)]
    assert "Zelda" not in json.dumps([r.path_key for r in rows])


def test_beacon_is_rate_limited_per_client(client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings
    from app.core.rate_limit import pageview_limiter

    pageview_limiter.reset()
    monkeypatch.setattr(get_settings(), "pageview_rate_limit_per_minute", 3)
    for _ in range(6):
        assert _beacon(client, {"surface": "home"}) == 204
    assert db.scalar(select(PageViewCount.views)) == 3
    pageview_limiter.reset()


def test_traffic_reports_views_series_and_distinct_invitations(admin_client: TestClient, client: TestClient, db: Session) -> None:
    _mark(db, datetime(2026, 1, 1, tzinfo=UTC))
    with TestClient(app, base_url="http://testserver") as guest:
        inv = _published_with_reply(admin_client, guest)
    # 16:30 UTC on 2 Mar = 23:30 Jakarta (2 Mar); 17:30 UTC = 00:30 Jakarta (3 Mar).
    for hour, n in ((16, 2), (17, 5)):
        db.add(PageViewCount(bucket_start=datetime(2026, 3, 2, hour, tzinfo=UTC), surface="invitation",
                             path_key=inv["id"], source="direct", views=n))
    db.add(PageViewCount(bucket_start=datetime(2026, 3, 2, 10, tzinfo=UTC), surface="home", path_key="", source="search", views=7))
    db.commit()
    body = admin_client.get(f"{ADMIN}/metrics/traffic?from=2026-03-02&to=2026-03-03").json()
    inv_metrics = {m["key"]: m["value"] for m in body["invitations"]["metrics"]}
    assert inv_metrics["invitation_page_views"] == 7 and inv_metrics["invitations_with_views"] == 1
    assert body["invitations"]["series"] == [{"date": "2026-03-02", "value": 2}, {"date": "2026-03-03", "value": 5}]
    assert _metric(body["website"]["metrics"], "site_page_views")["value"] == 7
    assert {s["key"]: s["value"] for s in body["website"]["sources"]}["search"] == 7


# --- Operations ---------------------------------------------------------------------------


def test_operations_reports_only_measured_sources(admin_client: TestClient, db: Session) -> None:
    body = admin_client.get(f"{ADMIN}/operations").json()
    assert body["availability"] == {"status": "not_monitored"}
    assert body["backup"]["status"] == "not_monitored" and body["restore_test"]["status"] == "not_monitored"
    assert body["database"]["status"] == "ok" and body["database"]["size_bytes"] > 0
    assert body["request_metrics_since"] is None and body["groups"] == []  # disabled in tests
    assert body["links"] == []

    ops_service.record(db, kind="backup", status="success", recorded_at=datetime.now(UTC) - timedelta(hours=3), note=None)
    assert admin_client.get(f"{ADMIN}/operations").json()["backup"]["status"] == "ok"
    ops_service.record(db, kind="backup", status="failure", recorded_at=datetime.now(UTC) - timedelta(hours=1), note=None)
    assert admin_client.get(f"{ADMIN}/operations").json()["backup"]["status"] == "failed"
    ops_service.record(db, kind="restore_test", status="success", recorded_at=datetime.now(UTC) - timedelta(days=120), note=None)
    assert admin_client.get(f"{ADMIN}/operations").json()["restore_test"]["status"] == "stale"


def test_request_metrics_separate_server_errors_and_bound_p95(engine: Any, db: Session) -> None:
    prefix = "/api/v1"
    assert route_group("POST", f"{prefix}/public/invitations/abc/rsvp", prefix) == "rsvp_submit"
    assert route_group("PUT", f"{prefix}/public/invitations/abc/rsvp/mine", prefix) == "rsvp_submit"
    assert route_group("POST", f"{prefix}/invitations/x/publish", prefix) == "publish"
    assert route_group("POST", f"{prefix}/invitations/x/assets", prefix) == "upload"
    assert route_group("GET", f"{prefix}/public/invitations/abc", prefix) == "public_invitation"
    assert route_group("GET", f"{prefix}/admin/me", prefix) == "api_other"
    assert route_group("GET", "/media/x.webp", prefix) is None

    rec = RequestMetricsRecorder()
    now = datetime.now(UTC)
    for _ in range(18):
        rec.observe("publish", 200, 80, now)
    rec.observe("publish", 422, 90, now)   # validation error: a client error, not a system failure
    rec.observe("publish", 500, 3000, now)
    assert rec.flush(sessionmaker(bind=engine)) == 1
    rec.observe("publish", 200, 120, now)
    rec.flush(sessionmaker(bind=engine))   # additive upsert
    _mark(db, now - timedelta(days=1), "request_metrics")
    groups = {g["key"]: g for g in ops_service.request_groups(db, now, 24)}
    pub = groups["publish"]
    assert (pub["requests"], pub["client_errors"], pub["server_errors"]) == (21, 1, 1)
    assert pub["p95_ms_upper_bound"] == 250 and pub["p95_over_max"] is False
    assert groups["upload"]["requests"] == 0 and groups["upload"]["p95_ms_upper_bound"] is None


def test_make_period_defaults_to_last_30_local_days() -> None:
    p = admin_metrics_service.make_period(None, None, None, now=datetime(2026, 3, 31, 18, 0, tzinfo=UTC))
    # 18:00 UTC on 31 Mar is already 1 Apr in Jakarta.
    assert (p.from_date, p.to_date) == (date(2026, 3, 3), date(2026, 4, 1))
    assert p.end_utc == datetime(2026, 4, 1, 17, 0, tzinfo=UTC)


def test_invitation_published_event_is_atomic_with_publish(admin_client: TestClient, db: Session) -> None:
    iid = create_invitation(admin_client, "birthday", themeId="temuvibe-elegant")["id"]
    assert admin_client.post(f"{INV}/{iid}/publish").status_code == 422  # blocked: incomplete
    assert db.scalar(select(ProductEvent).where(ProductEvent.event == "invitation_published")) is None
    assert db.scalar(select(Invitation.status).where(Invitation.id == uuid.UUID(iid))) == "draft"


@pytest.mark.parametrize("query", ["cohort_to=9999-12-31", "cohort_from=0001-01-01&cohort_to=0001-01-05"])
def test_invalid_cohorts_are_rejected(admin_client: TestClient, query: str) -> None:
    assert admin_client.get(f"{ADMIN}/metrics/growth?{query}").status_code == 422


def test_cross_site_admin_requests_are_refused(admin_client: TestClient, db: Session) -> None:
    user_id = admin_client.get(f"{ADMIN}/me").json()["user"]["id"]
    response = admin_client.get(f"{ADMIN}/users/{user_id}", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403
    assert admin_client.get(f"{ADMIN}/me", headers={"Sec-Fetch-Site": "same-site"}).status_code == 403
    assert db.scalar(select(AdminAuditEvent).where(AdminAuditEvent.action == "user.viewed")) is None
    assert admin_client.get(f"{ADMIN}/me", headers={"Sec-Fetch-Site": "same-origin"}).status_code == 200
    assert admin_client.get(f"{ADMIN}/me", headers={"Sec-Fetch-Site": "none"}).status_code == 200


def test_inactive_super_admin_does_not_count_as_remaining(admin_client: TestClient, other_client: TestClient, db: Session) -> None:
    _grant(db, "couple-b@example.com", "super_admin")
    db.execute(update(User).where(User.email == "couple-b@example.com").values(is_active=False))
    db.commit()
    a_id = admin_client.get(f"{ADMIN}/me").json()["user"]["id"]
    response = admin_client.delete(f"{ADMIN}/access/grants/{a_id}/super_admin")
    assert response.status_code == 409 and response.json()["error"]["code"] == "last_super_admin"


def test_templates_published_counts_first_publications_only(admin_client: TestClient, db: Session) -> None:
    _mark(db, datetime.now(UTC) - timedelta(days=40))
    iid = create_invitation(admin_client, "birthday", themeId="temuvibe-elegant")["id"]
    make_publishable(admin_client, iid)
    publish(admin_client, iid)
    publish(admin_client, iid)  # republish
    items = {t["id"]: t for t in admin_client.get(f"{ADMIN}/templates").json()["items"]}
    assert items["temuvibe-elegant"]["published_in_period"]["value"] == 1
    flags = [e.properties["first"] for e in db.scalars(select(ProductEvent).where(ProductEvent.event == "invitation_published").order_by(ProductEvent.id))]
    assert flags == [True, False]


def test_beacon_per_invitation_limit(admin_client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings
    from app.core.rate_limit import pageview_limiter, pageview_slug_limiter

    with TestClient(app, base_url="http://testserver") as guest:
        inv = _published_with_reply(admin_client, guest)
        pageview_limiter.reset()
        pageview_slug_limiter.reset()
        monkeypatch.setattr(get_settings(), "pageview_slug_rate_limit_per_minute", 2)
        for _ in range(4):
            _beacon(guest, {"surface": "invitation", "slug": inv["slug"]})
    assert db.scalar(select(PageViewCount.views).where(PageViewCount.surface == "invitation")) == 2
    pageview_limiter.reset()
    pageview_slug_limiter.reset()


def test_request_metrics_keep_sent_status_and_survive_failed_flush(engine: Any) -> None:
    import asyncio

    from app.core.request_metrics import RequestMetricsMiddleware

    rec = RequestMetricsRecorder()

    async def app_disconnects(scope: Any, receive: Any, send: Any) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise asyncio.CancelledError  # client went away mid-body

    async def app_crashes(scope: Any, receive: Any, send: Any) -> None:
        raise RuntimeError("boom")

    async def run(inner: Any) -> None:
        mw = RequestMetricsMiddleware(inner, prefix="/api/v1", recorder=rec)

        async def send(_: Any) -> None:
            return None

        with pytest.raises(BaseException):
            await mw({"type": "http", "method": "GET", "path": "/api/v1/public/invitations/x"}, None, send)

    asyncio.run(run(app_disconnects))
    asyncio.run(run(app_crashes))
    tallies = rec.take()
    (counts,) = tallies.values()
    assert counts["requests"] == 2 and counts["server_errors"] == 1

    def broken() -> Any:
        raise RuntimeError("database down")

    rec.restore(tallies)
    assert rec.flush(broken) == 0
    assert sum(t["requests"] for t in rec.take().values()) == 2  # kept for the next attempt

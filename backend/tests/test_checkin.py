"""Owner-only check-ins track arrivals separately from RSVP plans."""
import csv
import io
import threading
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.models import Invitation
from app.services.rsvp_service import adjust_check_in
from tests.invitation_helpers import INV
from tests.test_rsvp import _published, rsvp


def test_check_in_owner_validation_totals_and_csv(auth_client: TestClient, other_client: TestClient) -> None:
    inv = _published(auth_client)
    response = rsvp(auth_client, inv['slug'], {'name': 'Test guest', 'attendance': 'attending', 'partySize': 3})
    assert response.status_code == 201
    response_id = response.json()['id']
    path = f"{INV}/{inv['id']}/rsvp-responses/{response_id}/check-in"
    assert other_client.patch(path, json={'delta': 1}).status_code == 404
    for invalid in (0, 2, -2, True, '1'):
        assert auth_client.patch(path, json={'delta': invalid}).status_code == 422
    assert auth_client.patch(path, json={'delta': -1}).status_code == 422
    assert auth_client.patch(path, json={'delta': 1}).json() == {'checkedInPeople': 1}
    assert auth_client.patch(path, json={'delta': 1}).json() == {'checkedInPeople': 2}
    result = auth_client.get(f"{INV}/{inv['id']}/rsvp-responses").json()
    assert result['items'][0]['checkedInPeople'] == 2
    assert result['summary']['checkedInPeople'] == 2
    assert result['summary']['attendingPeople'] == 3
    exported = auth_client.get(f"{INV}/{inv['id']}/rsvp-responses.csv").text.lstrip('\ufeff')
    assert list(csv.DictReader(io.StringIO(exported)))[0]['Checked-in people'] == '2'
    assert auth_client.patch(path, json={'delta': -1}).json() == {'checkedInPeople': 1}
    for _ in range(19):
        assert auth_client.patch(path, json={'delta': 1}).status_code == 200
    assert auth_client.patch(path, json={'delta': 1}).status_code == 422
    assert auth_client.get(f"{INV}/{inv['id']}/rsvp-responses").json()['summary']['checkedInPeople'] == 20


def test_simultaneous_checkins_do_not_lose_arrivals(auth_client: TestClient, engine: Engine) -> None:
    inv = _published(auth_client)
    reply = rsvp(auth_client, inv['slug'], {'name': 'Concurrent', 'attendance': 'attending', 'partySize': 2})
    response_id = reply.json()['id']
    make_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    barrier = threading.Barrier(2)
    results: list[int] = []
    errors: list[Exception] = []

    def arrive() -> None:
        session = make_session()
        try:
            invitation = session.get(Invitation, uuid.UUID(inv['id']))
            assert invitation is not None
            barrier.wait(timeout=10)
            results.append(adjust_check_in(session, invitation, response_id, 1))
        except Exception as exc:
            errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=arrive) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not errors
    assert not any(thread.is_alive() for thread in threads)
    assert sorted(results) == [1, 2]
    assert auth_client.get(f"{INV}/{inv['id']}/rsvp-responses").json()['summary']['checkedInPeople'] == 2

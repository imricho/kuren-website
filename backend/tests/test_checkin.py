"""Owner-only check-in totals are independent of RSVP plans."""
from fastapi.testclient import TestClient
from tests.invitation_helpers import INV, PUBLIC_INV
from tests.test_rsvp import _published, rsvp


def test_check_in_is_owner_only_and_updates_totals(auth_client: TestClient, other_client: TestClient) -> None:
    inv = _published(auth_client)
    response = rsvp(auth_client, inv['slug'], {'name': 'Test guest', 'attendance': 'attending', 'partySize': 3})
    assert response.status_code == 201
    response_id = response.json()['id']
    path = f"{INV}/{inv['id']}/rsvp-responses/{response_id}/check-in"
    assert other_client.put(path, json={'checkedInPeople': 2}).status_code == 404
    assert auth_client.put(path, json={'checkedInPeople': 21}).status_code == 422
    assert auth_client.put(path, json={'checkedInPeople': 2}).status_code == 204
    result = auth_client.get(f"{INV}/{inv['id']}/rsvp-responses").json()
    assert result['items'][0]['checkedInPeople'] == 2
    assert result['summary']['checkedInPeople'] == 2
    assert result['summary']['attendingPeople'] == 3
    assert auth_client.put(path, json={'checkedInPeople': 1}).status_code == 204
    assert auth_client.get(f"{INV}/{inv['id']}/rsvp-responses").json()['summary']['checkedInPeople'] == 1

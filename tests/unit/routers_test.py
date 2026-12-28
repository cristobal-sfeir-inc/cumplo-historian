import json
from base64 import b64encode
from collections.abc import Generator
from unittest.mock import MagicMock

import pytest
import ulid
from cumplo_common.database import firestore
from cumplo_common.models import User
from fastapi.testclient import TestClient

from cumplo_historian.dependencies import get_store
from cumplo_historian.main import app
from tests.conftest import build, listing, minute

HEADERS = {"X-API-KEY": "key"}


@pytest.fixture
def user() -> User:
    return User.model_validate({
        "id": str(ulid.new()), "name": "Someone", "api_key": "key", "email": "a@example.com", "is_admin": True
    })  # fmt: skip


@pytest.fixture
def store() -> MagicMock:
    mock = MagicMock()
    mock.get_presences.return_value = []
    mock.get_opportunities.return_value = {}
    return mock


@pytest.fixture
def api(user: User, store: MagicMock, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient]:
    users = MagicMock()
    users.get.return_value = user
    monkeypatch.setitem(firestore.client.__dict__, "users", users)
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app)
    app.dependency_overrides.clear()


def push(content: object, **message: str) -> dict:
    """Wrap a content the way Pub/Sub does."""
    data = b64encode(json.dumps(content).encode()).decode()
    return {"message": {"data": data, "messageId": "1", "attributes": {"id_user": "x"}, **message}, "subscription": "x"}


def test_conditions_use_the_date_of_the_message(api: TestClient, store: MagicMock) -> None:
    """Should record when it was published, not when it arrived."""
    body = push([build(1).json(), build(2, 30).json()], publish_time="2027-01-04T12:00:00Z")
    assert api.post("/history/conditions", json=body).status_code == 204
    funding_requests, read_at = store.record_conditions.call_args.args
    assert read_at == minute(0)
    assert funding_requests == [build(1), build(2, 30)]


def test_conditions_without_a_date(api: TestClient, store: MagicMock) -> None:
    """Should refuse a reading whose date is unknown."""
    assert api.post("/history/conditions", json=push([build().json()])).status_code == 400
    assert api.post("/history/conditions", json=[build().json()], headers=HEADERS).status_code == 400
    store.record_conditions.assert_not_called()


def test_listing(api: TestClient, store: MagicMock) -> None:
    """Should survive the trip through Pub/Sub."""
    assert api.post("/history/listing", json=push(listing(0, [1, 2], [3]).json())).status_code == 204
    assert store.record_listing.call_args.args == (listing(0, [1, 2], [3]),)


@pytest.mark.parametrize("path", ["/history/conditions", "/history/listing"])
def test_only_the_system_records(api: TestClient, user: User, store: MagicMock, path: str) -> None:
    """Should reject other users."""
    user.is_admin = False
    assert api.post(path, json=push([]), headers=HEADERS).status_code == 403
    assert not store.method_calls


@pytest.mark.parametrize(("days", "status"), [("1", 200), ("365", 200), ("0", 422), ("366", 422), ("x", 422)])
def test_fill_speed(api: TestClient, days: str, status: int) -> None:
    """Should accept up to a year."""
    assert api.get("/market/fill-speed", params={"days": days}, headers=HEADERS).status_code == status


def test_requires_authentication(api: TestClient) -> None:
    """Should reject anonymous requests."""
    assert api.get("/market/fill-speed").status_code == 401
    assert api.post("/history/listing", json=listing(0, []).json()).status_code == 401

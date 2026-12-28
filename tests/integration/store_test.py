"""
Run against the Firestore emulator.

See `make integration`.

"""

import os
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor

import pytest
import ulid
from google.cloud.firestore import Client

from cumplo_historian.business import fill_speed
from cumplo_historian.integrations.firestore import FirestoreHistoryStore
from tests.conftest import build, listing, minute

pytestmark = pytest.mark.skipif(not os.getenv("FIRESTORE_EMULATOR_HOST"), reason="Needs the Firestore emulator")

COPIES = 10


@pytest.fixture
def client() -> Generator[Client]:
    client = Client(project=f"test-{ulid.new()}".lower(), database="market")
    yield client
    client.close()


@pytest.fixture
def store(client: Client) -> FirestoreHistoryStore:
    return FirestoreHistoryStore(client)


def count_points(client: Client, id_: int) -> int:
    return len(list(client.collection("opportunities").document(str(id_)).collection("points").stream()))


def test_points_are_only_changes(client: Client, store: FirestoreHistoryStore) -> None:
    """Should store a point for each change and nothing for the repeated readings."""
    raised = [0, 0, 10, 10, 10, 60, 60]
    changes = [store.record_conditions([build(1, x), build(2)], minute(at)) for at, x in enumerate(raised)]
    assert changes == [2, 0, 1, 0, 0, 1, 0]
    assert (count_points(client, 1), count_points(client, 2)) == (3, 1)

    stored = store.get_opportunities([1, 2, 3])
    assert set(stored) == {1, 2}
    assert stored[1].latest.conditions.raised == pytest.approx(0.6)
    assert stored[1].reached["50"].at == minute(5)


def test_unread_opportunity_keeps_its_history(client: Client, store: FirestoreHistoryStore) -> None:
    """Should continue where it was when it can be read again."""
    store.record_conditions([build(1, 10)], minute(0))
    store.record_conditions([build(2)], minute(1))
    assert store.record_conditions([build(1, 10), build(2)], minute(2)) == 0
    assert count_points(client, 1) == 1


def test_same_message_many_times_at_once(client: Client, store: FirestoreHistoryStore) -> None:
    """Should record a repeated message once."""
    store.record_conditions([build(1)], minute(0))
    store.record_listing(listing(0, [1, 2]))

    def record(_: int) -> int:
        return store.record_conditions([build(1, 20)], minute(1)) + store.record_listing(listing(1, [1]))

    with ThreadPoolExecutor(COPIES) as executor:
        changes = list(executor.map(record, range(COPIES)))
    assert sum(changes) == 1
    assert count_points(client, 1) == 2
    watch = client.collection("state").document("watch").get().to_dict()
    assert watch
    assert watch["tracked"]["2"]["misses"] == 1


def test_out_of_order(store: FirestoreHistoryStore) -> None:
    """Should not go back in time."""
    store.record_conditions([build(1, 50)], minute(5))
    assert store.record_conditions([build(1, 20)], minute(4)) == 0
    assert store.get_opportunities([1])[1].latest.at == minute(5)


def test_whole_life(store: FirestoreHistoryStore) -> None:
    """Should follow an opportunity from its appearance until it's gone, and measure it."""
    store.record_listing(listing(0, []))
    for at, raised in enumerate([0, 30, 55, 92], start=1):
        store.record_conditions([build(1, raised)], minute(at))
        store.record_listing(listing(at, [1]))
    store.record_listing(listing(5, [], [1]))
    for at in (6, 7, 8):
        store.record_listing(listing(at, []))

    presences = store.get_presences(minute(0))
    assert [(x.id, x.is_gone, x.last_seen) for x in presences] == [(1, True, minute(5))]
    assert store.get_presences(minute(2)) == []
    result = fill_speed.measure(presences, store.get_opportunities([1]))
    assert [x.median_minutes for x in result.products[0].milestones] == [2, 3, 4]

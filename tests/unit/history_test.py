from itertools import starmap
from random import Random

import pytest
from cumplo_common.models import Listing

from cumplo_historian.business import history
from cumplo_historian.models import Board, Moment, Opportunity, Presence, Watch
from tests.conftest import build, listing, minute


def replay(listings: list[Listing]) -> tuple[Watch, dict[int, Presence], list[Presence]]:
    """Follow several listings, storing the changes like the database does."""
    watch, stored, log = Watch(), {}, []
    for item in listings:
        returning = {x: stored[x] for x in history.find_untracked(watch, item) if x in stored}
        watch, changed = history.follow(watch, item, returning)
        stored |= {x.id: x for x in changed}
        log += changed
    return watch, stored, log


class TestConditions:
    def test_only_what_changed(self) -> None:
        """Should find new and different opportunities, and ignore the rest."""
        board = history.update_board(Board(), [build(1), build(2)], minute(0))
        assert [x.id for x in history.find_changes(board, [build(1), build(2, 5), build(3)], minute(1))] == [2, 3]

    @pytest.mark.parametrize("at", [0, -1])
    def test_repeated_or_old_reading(self, at: int) -> None:
        """Should not go back in time."""
        board = history.update_board(Board(), [build(1, 50)], minute(0))
        assert history.find_changes(board, [build(1, 10)], minute(at)) == []
        assert history.update_board(board, [build(1, 10)], minute(at)) is board

    @pytest.mark.parametrize("change", [{"irr": 13}, {"investors": 4}, {"amount": 9}, {"due_date": "2027-07-01"}])
    def test_every_condition_counts(self, change: dict) -> None:
        """Should notice a change in any of the conditions."""
        board = history.update_board(Board(), [build()], minute(0))
        assert len(history.find_changes(board, [build(**change)], minute(1))) == 1

    def test_milestones(self) -> None:
        """Should remember the first time that each percentage was reached."""
        opportunity: Opportunity | None = None
        for at, raised in enumerate([0, 49.99, 50, 60, 40, 95]):
            updated = history.update_opportunity(opportunity, build(raised=raised), minute(at), minute(at - 1))
            opportunity = updated or opportunity
        assert opportunity
        assert {k: v.at for k, v in opportunity.reached.items()} == {"50": minute(2), "90": minute(5)}

    def test_nothing_new(self) -> None:
        """Should return nothing when it's the same or older than what is known."""
        known = history.update_opportunity(None, build(raised=10), minute(5), None)
        assert history.update_opportunity(known, build(raised=10), minute(6), None) is None
        assert history.update_opportunity(known, build(raised=5), minute(4), None) is None


class TestPresence:
    def test_appears(self) -> None:
        """Should know between which readings an opportunity appeared."""
        _, stored, _ = replay([listing(0, [1]), listing(1, [1, 2])])
        assert not stored[1].first_seen.is_precise
        assert stored[2].first_seen == Moment(at=minute(1), previous_reading=minute(0))
        assert stored[2].first_seen.is_precise

    def test_gone_after_three_readings(self) -> None:
        """Should wait for three readings, and keep the last time that it was seen."""
        listings = [listing(0, [1]), listing(1, []), listing(2, [])]
        watch, stored, _ = replay(listings)
        assert not stored[1].is_gone
        assert "1" in watch.tracked

        watch, stored, _ = replay([*listings, listing(3, [])])
        assert stored[1].is_gone
        assert stored[1].last_seen == minute(0)
        assert not watch.tracked

    def test_misses_must_be_consecutive(self) -> None:
        """Should start counting again when it comes back."""
        items = [[1], [], [], [1], [], []]
        watch, stored, _ = replay(list(starmap(listing, enumerate(items))))
        assert not stored[1].is_gone
        assert watch.tracked["1"].misses == 2

    def test_time_without_readings_is_not_an_absence(self) -> None:
        """Should not consider anything gone because of an outage."""
        watch, stored, _ = replay([listing(0, [1]), listing(600, []), listing(601, [1])])
        assert not stored[1].is_gone
        assert watch.tracked["1"].misses == 0

    def test_comes_back(self) -> None:
        """Should keep when it was first seen."""
        items = [[], [1], [], [], [], [1]]
        _, stored, log = replay(list(starmap(listing, enumerate(items))))
        assert not stored[1].is_gone
        assert stored[1].first_seen.at == minute(1)
        assert [x.is_gone for x in log] == [False, True, False]

    def test_funded(self) -> None:
        """Should remember the first time that it was funded, and forget it if it opens again."""
        listings = [listing(0, [1]), listing(1, [], [1]), listing(2, [], [1])]
        _, stored, log = replay(listings)
        assert stored[1].funded
        assert stored[1].funded.at == minute(1)
        assert len(log) == 2
        assert replay([*listings, listing(3, [1])])[1][1].funded is None

    @pytest.mark.parametrize("at", [5, 4])
    def test_repeated_or_old_listing(self, at: int) -> None:
        """Should not count a repeated message as another absence."""
        watch, _, _ = replay([listing(0, [1]), listing(5, [])])
        assert history.follow(watch, listing(at, []), {}) == (watch, [])

    def test_random_days(self) -> None:
        """Should reach the same result as a simple count over the whole day, whatever happens."""
        random = Random(7)  # noqa: S311
        for _ in range(300):
            days = [[x for x in range(6) if random.random() < 0.6] for _ in range(25)]
            listings = list(starmap(listing, enumerate(days)))
            repeated = [x for item in listings for x in [item] * random.randint(1, 3)]
            watch, stored, _ = replay(repeated)
            for id_ in range(6):
                seen = [at for at, x in enumerate(days) if id_ in x]
                if not seen:
                    assert id_ not in stored
                    continue
                assert stored[id_].first_seen.at == minute(seen[0])
                assert stored[id_].is_gone == (len(days) - 1 - seen[-1] >= 3)
                assert stored[id_].is_gone == (str(id_) not in watch.tracked)

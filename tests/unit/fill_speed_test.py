from cumplo_historian.business import fill_speed, history
from cumplo_historian.models import Moment, Opportunity, Presence
from tests.conftest import build, minute


def observe(id_: int, *points: tuple[float, float], **changes: object) -> Opportunity:
    """Record what an opportunity had raised at several minutes, reading once per minute."""
    result: Opportunity | None = None
    for at, raised in points:
        result = history.update_opportunity(result, build(id_, raised, **changes), minute(at), minute(at - 1))
    assert result
    return result


def present(id_: int, at: float, gap: float = 1, funded: float | None = None, **changes: object) -> Presence:
    moment = None if funded is None else Moment(at=minute(funded), previous_reading=minute(funded - 1))
    first_seen = Moment(at=minute(at), previous_reading=minute(at - gap))
    return Presence.model_validate({
        "id": id_, "first_seen": first_seen, "last_seen": minute(at), "funded": moment, **changes
    })  # fmt: skip


def test_times() -> None:
    """Should measure from the moment that each opportunity appeared."""
    opportunities = {1: observe(1, (0, 0), (10, 50), (20, 90)), 2: observe(2, (5, 0), (35, 60))}
    result = fill_speed.measure([present(1, 0, funded=30), present(2, 5)], opportunities)
    half, most, all_ = result.products[0].milestones
    assert (half.percentage, half.reached, half.timed) == (50, 2, 2)
    assert (half.median_minutes, half.fastest_minutes, half.slowest_minutes) == (20, 10, 30)
    assert (most.reached, most.median_minutes) == (1, 20)
    assert (all_.percentage, all_.reached, all_.median_minutes) == (100, 1, 30)


def test_funded_without_intermediate_readings() -> None:
    """Should count every percentage as reached when it was funded at once."""
    result = fill_speed.measure([present(1, 0, funded=2)], {1: observe(1, (0, 10))})
    assert [x.median_minutes for x in result.products[0].milestones] == [2, 2, 2]


def test_unknown_start_is_excluded() -> None:
    """Should leave out what appeared overnight, and what could never be read."""
    result = fill_speed.measure([present(1, 0, gap=660), present(2, 0)], {1: observe(1, (0, 0))})
    assert (result.excluded, result.products, result.first_seen) == (2, [], None)


def test_reached_overnight_has_no_time() -> None:
    """Should count it as reached, but not make up how long it took."""
    opportunity = observe(1, (0, 0))
    after_the_night = history.update_opportunity(opportunity, build(1, 70), minute(700), minute(40))
    assert after_the_night
    half = fill_speed.measure([present(1, 0)], {1: after_the_night}).products[0].milestones[0]
    assert (half.reached, half.timed, half.median_minutes) == (1, 0, None)


def test_gone_unfunded() -> None:
    """Should not assume that what disappeared was funded."""
    product = fill_speed.measure([present(1, 0, is_gone=True)], {1: observe(1, (0, 0), (5, 95))}).products[0]
    assert product.gone_unfunded == 1
    assert product.milestones[-1].reached == 0


def test_products_are_apart() -> None:
    """Should measure each product on its own."""
    opportunities = {1: observe(1, (0, 0)), 2: observe(2, (0, 0), credit_type="WORKING CAPITAL")}
    result = fill_speed.measure([present(1, 0), present(2, 0)], opportunities)
    assert [(x.credit_type, x.opportunities) for x in result.products] == [("FACTORING", 1), ("WORKING CAPITAL", 1)]


def test_empty() -> None:
    """Should answer without data."""
    assert fill_speed.measure([], {}).json() == {"excluded": 0, "products": []}

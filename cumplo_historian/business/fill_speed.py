"""How long opportunities take to get funded."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import datetime
from statistics import median

from cumplo_common.models import CreditType
from cumplo_common.models.base_model import BaseModel
from pydantic import Field

from cumplo_historian.models import Moment, Opportunity, Presence

from .history import MILESTONES

FUNDED = 100


class Milestone(BaseModel):
    """
    Time that it takes to raise a percentage of the amount.

    The times come only from the opportunities counted in `timed`. The others that `reached` it did so while nobody was
    looking, such as during the night.

    """

    percentage: int = Field(...)
    reached: int = Field(...)
    timed: int = Field(...)
    median_minutes: float | None = Field(default=None)
    fastest_minutes: float | None = Field(default=None)
    slowest_minutes: float | None = Field(default=None)


class ProductSpeed(BaseModel):
    """
    Speed of the opportunities of a product.

    `gone_unfunded` disappeared without being seen as funded, so nobody knows whether they were funded or withdrawn.

    """

    credit_type: CreditType = Field(...)
    opportunities: int = Field(...)
    gone_unfunded: int = Field(...)
    milestones: list[Milestone] = Field(...)


class FillSpeed(BaseModel):
    """
    Speed of every product.

    `excluded` counts the opportunities whose start is unknown, or that could never be read.

    """

    first_seen: datetime | None = Field(default=None)
    last_seen: datetime | None = Field(default=None)
    excluded: int = Field(...)
    products: list[ProductSpeed] = Field(...)


def measure(presences: Iterable[Presence], opportunities: Mapping[int, Opportunity]) -> FillSpeed:
    """Measure how long each product takes to reach every milestone."""
    products: dict[CreditType, list[tuple[Presence, Opportunity]]] = defaultdict(list)
    excluded = 0
    for presence in presences:
        opportunity = opportunities.get(presence.id)
        if opportunity and presence.first_seen.is_precise:
            products[opportunity.credit_type].append((presence, opportunity))
        else:
            excluded += 1

    included = [presence.first_seen.at for items in products.values() for presence, _ in items]
    return FillSpeed(
        first_seen=min(included, default=None),
        last_seen=max(included, default=None),
        excluded=excluded,
        products=[
            ProductSpeed(
                credit_type=credit_type,
                opportunities=len(items),
                gone_unfunded=sum(presence.is_gone and not presence.funded for presence, _ in items),
                milestones=[_measure_milestone(items, percentage) for percentage in (*MILESTONES, FUNDED)],
            )
            for credit_type, items in sorted(products.items())
        ],
    )


def _measure_milestone(items: list[tuple[Presence, Opportunity]], percentage: int) -> Milestone:
    """Measure the time that a group of opportunities takes to reach a percentage."""
    reached = [(presence, moment) for presence, x in items if (moment := _find_moment(presence, x, percentage))]
    minutes = [
        max(0.0, (moment.at - presence.first_seen.at).total_seconds() / 60)
        for presence, moment in reached
        if moment.is_precise
    ]
    return Milestone(
        percentage=percentage,
        reached=len(reached),
        timed=len(minutes),
        median_minutes=round(median(minutes), 1) if minutes else None,
        fastest_minutes=round(min(minutes), 1) if minutes else None,
        slowest_minutes=round(max(minutes), 1) if minutes else None,
    )


def _find_moment(presence: Presence, opportunity: Opportunity, percentage: int) -> Moment | None:
    """
    Find when a percentage was reached.

    Being funded implies having reached all of them.

    """
    return opportunity.reached.get(str(percentage)) or presence.funded

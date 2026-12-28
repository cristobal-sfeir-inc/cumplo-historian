"""What is remembered about each opportunity."""

from datetime import datetime, timedelta

from cumplo_common.models import CreditType, Currency, DurationUnit, FundingRequest
from cumplo_common.models.base_model import BaseModel
from pydantic import Field

MAXIMUM_GAP = timedelta(minutes=10)


class Moment(BaseModel):
    """
    Time at which something was first noticed.

    It happened at some point between the previous reading and this one.

    """

    at: datetime = Field(...)
    previous_reading: datetime | None = Field(default=None)

    @property
    def is_precise(self) -> bool:
        """Whether the previous reading is close enough, which isn't the case after a night or an outage."""
        return self.previous_reading is not None and self.at - self.previous_reading <= MAXIMUM_GAP


class Conditions(BaseModel):
    """Everything about an opportunity that may change while it's open."""

    amount: int = Field(...)
    remaining: int = Field(...)
    raised: float = Field(...)
    investors: int = Field(...)
    irr: float = Field(...)
    net_annual_return: float | None = Field(default=None)
    duration: int = Field(...)
    duration_unit: DurationUnit = Field(...)
    due_date: str = Field(...)

    @classmethod
    def of(cls, funding_request: FundingRequest) -> "Conditions":
        """Take the conditions of a funding request."""
        net_annual_return = funding_request.net_annual_return
        return cls(
            amount=funding_request.amount,
            remaining=funding_request.maximum_investment,
            raised=float(funding_request.raised_percentage),
            investors=funding_request.investors,
            irr=float(funding_request.irr),
            net_annual_return=None if net_annual_return is None else float(net_annual_return),
            duration=funding_request.duration.value,
            duration_unit=funding_request.duration.unit,
            due_date=funding_request.due_date,
        )


class Point(BaseModel):
    """Conditions of an opportunity since a given moment."""

    at: datetime = Field(...)
    conditions: Conditions = Field(...)


class Opportunity(BaseModel):
    """An opportunity, its latest conditions and when it reached each milestone."""

    id: int = Field(...)
    credit_type: CreditType = Field(...)
    currency: Currency = Field(...)
    latest: Point = Field(...)
    reached: dict[str, Moment] = Field(default_factory=dict)


class Board(BaseModel):
    """Conditions of every opportunity in the latest reading, to notice what changed with a single read."""

    read_at: datetime | None = Field(default=None)
    conditions: dict[str, Conditions] = Field(default_factory=dict)


class Presence(BaseModel):
    """When an opportunity was listed by Cumplo."""

    id: int = Field(...)
    first_seen: Moment = Field(...)
    last_seen: datetime = Field(...)
    funded: Moment | None = Field(default=None)
    misses: int = Field(default=0)
    is_gone: bool = Field(default=False)


class Watch(BaseModel):
    """Presence of every opportunity that isn't gone yet."""

    read_at: datetime | None = Field(default=None)
    tracked: dict[str, Presence] = Field(default_factory=dict)

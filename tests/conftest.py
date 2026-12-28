import os
from datetime import UTC, datetime, timedelta
from typing import Any

# NOTE: Must be set before the application is imported
os.environ.setdefault("IS_TESTING", "1")
os.environ.setdefault("CUMPLO_BASE_URL", "https://example.com/simulador")

from cumplo_common.models import FundingRequest, Listing

START = datetime(2027, 1, 4, 12, tzinfo=UTC)
AMOUNT = 10_000_000


def minute(value: float) -> datetime:
    """Get the time of a reading, in minutes since the start."""
    return START + timedelta(minutes=value)


def build(id_: int = 1, raised: float = 0, **changes: Any) -> FundingRequest:
    """Build a funding request that has raised a percentage of its amount."""
    empty = {"amount": 0, "count": 0}
    portfolio = dict.fromkeys(("cured", "active", "overdue", "on_time", "delinquent"), empty)
    payment = {"amount": 1_050_000, "capital": 1_000_000, "exit_fee": 0, "interest": 50_000, "date": "2027-06-01"}
    remaining = round(AMOUNT * (100 - raised) / 100)
    return FundingRequest.model_validate({
        "id": id_,
        "amount": AMOUNT,
        "irr": 12.5,
        "due_date": "2027-06-01",
        "raised_amount": AMOUNT - remaining,
        "maximum_investment": remaining,
        "investors": 3,
        "raised_percentage": raised / 100,
        "credit_type": "FACTORING",
        "simulation": {"exit_fee": 0, "upfront_fee": 0, "net_returns": 50_000, "installments": [payment]},
        "duration": {"unit": "DAY", "value": 148},
        "borrower": {"portfolio": portfolio},
        "currency": "CLP",
        **changes,
    })


def listing(at: float, open_: list[int], funded: list[int] | None = None) -> Listing:
    """Build a listing read at a given minute."""
    return Listing(read_at=minute(at), open=open_, funded=funded or [])

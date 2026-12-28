"""Public routes: endpoints that users call."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query

from cumplo_historian.business import fill_speed
from cumplo_historian.dependencies import Store

router = APIRouter(prefix="/market")


@router.get("/fill-speed")
def _get_fill_speed(store: Store, days: Annotated[int, Query(ge=1, le=365)] = 90) -> dict:
    """Get how long the opportunities that appeared in the last days took to get funded."""
    presences = store.get_presences(since=datetime.now(UTC) - timedelta(days=days))
    return fill_speed.measure(presences, store.get_opportunities(x.id for x in presences)).json()

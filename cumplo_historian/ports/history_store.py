"""Port through which the history is stored and read."""

from collections.abc import Iterable
from datetime import datetime
from typing import Protocol

from cumplo_common.models import FundingRequest, Listing

from cumplo_historian.models import Opportunity, Presence


class HistoryStore(Protocol):
    """
    Memory of the opportunities.

    Recording the same reading twice, or an older one, has no effect.

    """

    def record_conditions(self, funding_requests: list[FundingRequest], read_at: datetime) -> int:
        """Record the conditions that changed, and return how many opportunities did."""
        ...

    def record_listing(self, listing: Listing) -> int:
        """Record what appeared, was funded or disappeared, and return how many opportunities did."""
        ...

    def get_presences(self, since: datetime) -> list[Presence]:
        """Get the opportunities that appeared since a moment."""
        ...

    def get_opportunities(self, ids: Iterable[int]) -> dict[int, Opportunity]:
        """Get opportunities by ID, leaving out those that were never read."""
        ...

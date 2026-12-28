"""
Rules that decide what is worth remembering.

They're pure functions, because the storage may run them again when two workers coincide.

"""

from collections.abc import Mapping
from datetime import datetime

from cumplo_common.models import FundingRequest, Listing

from cumplo_historian.models import Board, Conditions, Moment, Opportunity, Point, Presence, Watch

MILESTONES = (50, 90)
MISSES_UNTIL_GONE = 3


def find_changes(board: Board, funding_requests: list[FundingRequest], read_at: datetime) -> list[FundingRequest]:
    """
    Find what is new or different since the latest reading.

    An old or repeated reading has no changes.

    """
    if board.read_at and read_at <= board.read_at:
        return []
    return [x for x in funding_requests if board.conditions.get(str(x.id)) != Conditions.of(x)]


def update_board(board: Board, funding_requests: list[FundingRequest], read_at: datetime) -> Board:
    """Replace the board with the latest reading, unless it's an old or repeated one."""
    if board.read_at and read_at <= board.read_at:
        return board
    return Board(read_at=read_at, conditions={str(x.id): Conditions.of(x) for x in funding_requests})


def update_opportunity(
    known: Opportunity | None, funding_request: FundingRequest, read_at: datetime, previous_reading: datetime | None
) -> Opportunity | None:
    """
    Update an opportunity with its new conditions.

    Args:
        known (Opportunity | None): What was known about it, if anything
        funding_request (FundingRequest): The funding request as it was read
        read_at (datetime): When it was read
        previous_reading (datetime | None): When the previous reading took place

    Returns:
        Opportunity | None: The updated opportunity, or None if there is nothing new

    """
    conditions = Conditions.of(funding_request)
    if known and (read_at <= known.latest.at or conditions == known.latest.conditions):
        return None

    reached = dict(known.reached) if known else {}
    for milestone in MILESTONES:
        if conditions.raised * 100 >= milestone and str(milestone) not in reached:
            reached[str(milestone)] = Moment(at=read_at, previous_reading=previous_reading)

    return Opportunity(
        id=funding_request.id,
        credit_type=funding_request.credit_type,
        currency=funding_request.currency,
        latest=Point(at=read_at, conditions=conditions),
        reached=reached,
    )


def find_untracked(watch: Watch, listing: Listing) -> list[int]:
    """Find the listed opportunities that aren't being followed, which may be new or have come back."""
    return [id_ for id_ in dict.fromkeys([*listing.open, *listing.funded]) if str(id_) not in watch.tracked]


def follow(watch: Watch, listing: Listing, returning: Mapping[int, Presence]) -> tuple[Watch, list[Presence]]:
    """
    Follow which opportunities appear, get funded and disappear.

    Args:
        watch (Watch): What was being followed
        listing (Listing): What Cumplo lists now
        returning (Mapping[int, Presence]): Opportunities that were gone and are listed again

    Returns:
        tuple[Watch, list[Presence]]: What to follow from now on, and the opportunities whose situation changed

    """
    if watch.read_at and listing.read_at <= watch.read_at:
        return watch, []

    now = Moment(at=listing.read_at, previous_reading=watch.read_at)
    funded = set(listing.funded) - set(listing.open)
    tracked: dict[str, Presence] = {}
    changed: list[Presence] = []

    for id_ in dict.fromkeys([*listing.open, *listing.funded]):
        before = watch.tracked.get(str(id_)) or returning.get(id_)
        presence = Presence(
            id=id_,
            first_seen=before.first_seen if before else now,
            last_seen=listing.read_at,
            funded=((before and before.funded) or now) if id_ in funded else None,
        )
        tracked[str(id_)] = presence
        if not before or before.is_gone or before.funded != presence.funded:
            changed.append(presence)

    for key, before in watch.tracked.items():
        if key in tracked:
            continue
        misses = before.misses + 1
        presence = before.model_copy(update={"misses": misses, "is_gone": misses >= MISSES_UNTIL_GONE})
        if presence.is_gone:
            changed.append(presence)
        else:
            tracked[key] = presence

    return Watch(read_at=listing.read_at, tracked=tracked), changed

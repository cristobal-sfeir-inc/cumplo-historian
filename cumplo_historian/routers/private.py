"""Private routes: endpoints that only the system calls."""

from datetime import datetime
from http import HTTPStatus
from logging import getLogger

from cumplo_common.models import FundingRequest, Listing
from fastapi import APIRouter, HTTPException
from fastapi.requests import Request

from cumplo_historian.dependencies import Store

logger = getLogger(__name__)

router = APIRouter(prefix="/history")


@router.post(path="/conditions", status_code=HTTPStatus.NO_CONTENT)
def _record_conditions(request: Request, payload: list[FundingRequest], store: Store) -> None:
    """Record the conditions of the funding requests that could be read."""
    event = getattr(request.state, "event", None)
    if not event or not event.message.publish_time:
        # NOTE: The time of arrival is no substitute, because a message may be delivered late or more than once
        raise HTTPException(HTTPStatus.BAD_REQUEST, detail="The reading has no date")

    changes = store.record_conditions(payload, datetime.fromisoformat(event.message.publish_time))
    logger.info(f"Recorded {changes} changes among {len(payload)} funding requests")


@router.post(path="/listing", status_code=HTTPStatus.NO_CONTENT)
def _record_listing(payload: Listing, store: Store) -> None:
    """Record which funding requests are listed."""
    changes = store.record_listing(payload)
    logger.info(f"Recorded {changes} changes in a listing of {len(payload.open)} open and {len(payload.funded)} funded")

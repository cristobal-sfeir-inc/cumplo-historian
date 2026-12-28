"""
Dependencies injected into the routers.

This is where the ports get their adapters.

"""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from google.cloud.firestore import Client

from cumplo_historian.integrations.firestore import FirestoreHistoryStore
from cumplo_historian.ports import HistoryStore
from cumplo_historian.utils.constants import MARKET_DATABASE, PROJECT_ID


@lru_cache(maxsize=1)
def get_store() -> HistoryStore:
    """Get the history, sharing its connections."""
    return FirestoreHistoryStore(Client(project=PROJECT_ID or None, database=MARKET_DATABASE))


Store = Annotated[HistoryStore, Depends(get_store)]

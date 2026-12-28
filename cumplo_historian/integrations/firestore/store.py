"""
Stores the history in Firestore.

- `state/board` and `state/watch`: the latest reading, so that each new one costs a single read when nothing changed.
- `opportunities/{id}`: latest conditions, with every change in its `points` subcollection.
- `presences/{id}`: when each opportunity was listed. `last_seen` is only updated when its situation changes.

"""

from collections.abc import Iterable
from datetime import datetime

from cumplo_common.models import FundingRequest, Listing
from cumplo_common.models.base_model import BaseModel
from google.cloud.firestore import Client, CollectionReference, DocumentReference, FieldFilter, Transaction
from google.cloud.firestore import transactional as run_in_transaction

from cumplo_historian.business import history
from cumplo_historian.models import Board, Opportunity, Presence, Watch


class FirestoreHistoryStore:
    """
    Memory of the opportunities, kept in Firestore.

    Each reading is recorded in one transaction, so it's either stored completely or not at all.

    """

    def __init__(self, client: Client) -> None:
        self._client = client
        self._opportunities: CollectionReference = client.collection("opportunities")
        self._presences: CollectionReference = client.collection("presences")
        self._board: DocumentReference = client.collection("state").document("board")
        self._watch: DocumentReference = client.collection("state").document("watch")

    def record_conditions(self, funding_requests: list[FundingRequest], read_at: datetime) -> int:
        """Record the conditions that changed, and return how many opportunities did."""

        @run_in_transaction
        def record(transaction: Transaction) -> int:
            board = self._read(self._board, Board, transaction) or Board()
            changes = history.find_changes(board, funding_requests, read_at)
            known = self._get(self._opportunities, Opportunity, (x.id for x in changes), transaction)

            updated = [
                history.update_opportunity(known.get(x.id), x, read_at, previous_reading=board.read_at) for x in changes
            ]
            for opportunity in filter(None, updated):
                document = self._opportunities.document(str(opportunity.id))
                point = document.collection("points").document(read_at.isoformat())
                transaction.set(document, opportunity.model_dump())
                transaction.set(point, opportunity.latest.model_dump())

            if (new := history.update_board(board, funding_requests, read_at)) is not board:
                transaction.set(self._board, new.model_dump())
            return len([x for x in updated if x])

        return record(self._client.transaction())

    def record_listing(self, listing: Listing) -> int:
        """Record what appeared, was funded or disappeared, and return how many opportunities did."""

        @run_in_transaction
        def record(transaction: Transaction) -> int:
            watch = self._read(self._watch, Watch, transaction) or Watch()
            returning = self._get(self._presences, Presence, history.find_untracked(watch, listing), transaction)
            new, changed = history.follow(watch, listing, returning)
            for presence in changed:
                transaction.set(self._presences.document(str(presence.id)), presence.model_dump())

            if new is not watch:
                transaction.set(self._watch, new.model_dump())
            return len(changed)

        return record(self._client.transaction())

    def get_presences(self, since: datetime) -> list[Presence]:
        """Get the opportunities that appeared since a moment."""
        query = self._presences.where(filter=FieldFilter("first_seen.at", ">=", since))
        return [Presence.model_validate(x.to_dict()) for x in query.stream()]

    def get_opportunities(self, ids: Iterable[int]) -> dict[int, Opportunity]:
        """Get opportunities by ID, leaving out those that were never read."""
        return self._get(self._opportunities, Opportunity, ids)

    @staticmethod
    def _read[Model: BaseModel](
        document: DocumentReference, model: type[Model], transaction: Transaction
    ) -> Model | None:
        """Read a document inside a transaction."""
        data = document.get(transaction=transaction).to_dict()
        return model.model_validate(data) if data else None

    def _get[Model: BaseModel](
        self,
        collection: CollectionReference,
        model: type[Model],
        ids: Iterable[int],
        transaction: Transaction | None = None,
    ) -> dict[int, Model]:
        """Get the documents that exist among several IDs."""
        if not (documents := [collection.document(str(id_)) for id_ in ids]):
            return {}
        snapshots = self._client.get_all(documents, transaction=transaction)
        return {int(x.id): model.model_validate(x.to_dict()) for x in snapshots if x.exists}

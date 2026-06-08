from __future__ import annotations
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class SubscriptionState:
    publisher_id: str
    subscriber_id: str
    track_kinds: set[str] = field(default_factory=set)
    active: bool = True


class SubscriptionManager:
    """Maintains NxN subscription relationships between participants."""

    def __init__(self):
        self._matrix: dict[str, dict[str, SubscriptionState]] = {}

    def subscribe(self, subscriber_id: str, publisher_id: str, kind: str):
        if subscriber_id not in self._matrix:
            self._matrix[subscriber_id] = {}

        if publisher_id not in self._matrix[subscriber_id]:
            self._matrix[subscriber_id][publisher_id] = SubscriptionState(
                publisher_id=publisher_id,
                subscriber_id=subscriber_id,
            )
        self._matrix[subscriber_id][publisher_id].track_kinds.add(kind)
        logger.info(f"{subscriber_id} subscribed to {publisher_id} [{kind}]")

    def unsubscribe(self, subscriber_id: str, publisher_id: str, kind: str | None = None):
        if subscriber_id not in self._matrix:
            return
        if publisher_id not in self._matrix[subscriber_id]:
            return

        state = self._matrix[subscriber_id][publisher_id]
        if kind:
            state.track_kinds.discard(kind)
            if not state.track_kinds:
                del self._matrix[subscriber_id][publisher_id]
        else:
            del self._matrix[subscriber_id][publisher_id]

    def get_publishers_for(self, subscriber_id: str) -> list[SubscriptionState]:
        return list(self._matrix.get(subscriber_id, {}).values())

    def get_subscribers_for(self, publisher_id: str) -> list[SubscriptionState]:
        result = []
        for subs in self._matrix.values():
            if publisher_id in subs:
                result.append(subs[publisher_id])
        return result

    def remove_participant(self, participant_id: str):
        self._matrix.pop(participant_id, None)
        for subs in self._matrix.values():
            subs.pop(participant_id, None)


subscription_manager = SubscriptionManager()

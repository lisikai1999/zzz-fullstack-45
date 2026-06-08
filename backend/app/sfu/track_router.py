from __future__ import annotations
import asyncio
import logging
import random
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class NetworkShapeConfig:
    bandwidth_kbps: int = 0
    loss_pct: float = 0.0
    delay_ms: float = 0.0
    enabled: bool = False


@dataclass
class SubscriptionLink:
    publisher_id: str
    subscriber_id: str
    track_id: str
    kind: str
    active_layer: int = 2
    network_shape: NetworkShapeConfig = field(default_factory=NetworkShapeConfig)


class TrackRouter:
    """Core selective forwarding engine. Routes published tracks to subscribers."""

    def __init__(self):
        self._subscriptions: dict[str, dict[str, SubscriptionLink]] = {}
        self._network_shapes: dict[str, NetworkShapeConfig] = {}

    def subscribe(
        self, subscriber_id: str, publisher_id: str, track_id: str, kind: str
    ) -> SubscriptionLink:
        if subscriber_id not in self._subscriptions:
            self._subscriptions[subscriber_id] = {}

        key = f"{publisher_id}:{track_id}"
        link = SubscriptionLink(
            publisher_id=publisher_id,
            subscriber_id=subscriber_id,
            track_id=track_id,
            kind=kind,
        )
        self._subscriptions[subscriber_id][key] = link
        logger.info(
            f"Subscription: {subscriber_id} -> {publisher_id}/{track_id} ({kind})"
        )
        return link

    def unsubscribe(self, subscriber_id: str, publisher_id: str, track_id: str):
        if subscriber_id in self._subscriptions:
            key = f"{publisher_id}:{track_id}"
            self._subscriptions[subscriber_id].pop(key, None)
            logger.info(f"Unsubscribed: {subscriber_id} -/-> {publisher_id}/{track_id}")

    def get_subscriptions(self, subscriber_id: str) -> list[SubscriptionLink]:
        return list(self._subscriptions.get(subscriber_id, {}).values())

    def get_subscribers_for_track(
        self, publisher_id: str, track_id: str
    ) -> list[SubscriptionLink]:
        key = f"{publisher_id}:{track_id}"
        result = []
        for subs in self._subscriptions.values():
            if key in subs:
                result.append(subs[key])
        return result

    def set_layer(self, subscriber_id: str, publisher_id: str, track_id: str, layer: int):
        if subscriber_id in self._subscriptions:
            key = f"{publisher_id}:{track_id}"
            link = self._subscriptions[subscriber_id].get(key)
            if link:
                link.active_layer = layer

    def set_network_shape(self, participant_id: str, config: NetworkShapeConfig):
        self._network_shapes[participant_id] = config
        for subs in self._subscriptions.get(participant_id, {}).values():
            subs.network_shape = config

    def get_network_shape(self, participant_id: str) -> NetworkShapeConfig:
        return self._network_shapes.get(participant_id, NetworkShapeConfig())

    async def should_drop_packet(self, subscriber_id: str) -> bool:
        shape = self._network_shapes.get(subscriber_id)
        if not shape or not shape.enabled:
            return False
        if shape.loss_pct > 0 and random.random() * 100 < shape.loss_pct:
            return True
        return False

    async def get_forward_delay(self, subscriber_id: str) -> float:
        shape = self._network_shapes.get(subscriber_id)
        if not shape or not shape.enabled:
            return 0.0
        return shape.delay_ms / 1000.0

    def remove_participant(self, participant_id: str):
        self._subscriptions.pop(participant_id, None)
        self._network_shapes.pop(participant_id, None)
        for subs in self._subscriptions.values():
            keys_to_remove = [
                k for k, v in subs.items() if v.publisher_id == participant_id
            ]
            for k in keys_to_remove:
                del subs[k]


track_router = TrackRouter()

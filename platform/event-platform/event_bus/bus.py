"""Transactional Outbox / Consumer Inbox Event Bus with Priority Lanes & DLQ (ARC-13 / TARC13)."""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Any

from event_contracts.envelope import EventEnvelope

PRIORITY_RANK = {
    "revocation": 0,
    "critical": 1,
    "high": 2,
    "normal": 3,
}
MAX_RETRIES = 8

# Prohibited keys in broker payloads so raw PHI or secrets never enter queues
FORBIDDEN_BROKER_KEYS = frozenset({"value_number", "value_category", "waveform", "oauth_token", "raw_prompt", "receipt_raw"})


@dataclass(order=True)
class PriorityQueueItem:
    priority: int
    seq: int
    envelope: EventEnvelope = field(compare=False)
    payload: dict[str, Any] = field(compare=False)
    attempts: int = field(default=0, compare=False)


class EventBus:
    """In-memory deterministic outbox/inbox event bus enforcing schema, dedup, monotonicity, and DLQ."""

    def __init__(self) -> None:
        self._seq = 0
        self._queue: list[PriorityQueueItem] = []
        self._published_ids: set[str] = set()
        self._consumer_inbox: dict[str, set[str]] = {}
        self._in_flight: dict[tuple[str, str], PriorityQueueItem] = {}
        self._aggregate_revisions: dict[tuple[str, str], int] = {}
        self._dlq: list[tuple[EventEnvelope, str]] = []

    def publish(
        self,
        envelope: EventEnvelope,
        payload: dict[str, Any] | None = None,
        *,
        priority: str = "normal",
    ) -> bool:
        """Validate envelope, block raw PHI/secrets, deduplicate outbox, and enqueue by priority."""
        safe_payload = dict(payload or {})
        leaked = FORBIDDEN_BROKER_KEYS.intersection(safe_payload.keys())
        if leaked:
            raise ValueError(f"Forbidden raw PHI/secret keys in broker payload: {sorted(leaked)}")
        if envelope.event_id in self._published_ids:
            return False

        agg_key = (envelope.tenant_ref, envelope.aggregate_id)
        last_rev = self._aggregate_revisions.get(agg_key, -1)
        if envelope.aggregate_revision < last_rev:
            # Stale out-of-order aggregate revision ignored safely
            return False

        self._published_ids.add(envelope.event_id)
        self._aggregate_revisions[agg_key] = envelope.aggregate_revision
        self._seq += 1
        rank = PRIORITY_RANK.get(priority, PRIORITY_RANK["normal"])
        heapq.heappush(
            self._queue,
            PriorityQueueItem(priority=rank, seq=self._seq, envelope=envelope, payload=safe_payload, attempts=0),
        )
        return True

    def consume_next(self, consumer: str) -> tuple[EventEnvelope, dict[str, Any]] | None:
        """Pop highest-priority undelivered event for consumer; deduplicate via consumer inbox."""
        seen = self._consumer_inbox.setdefault(consumer, set())
        while self._queue:
            item = heapq.heappop(self._queue)
            if item.envelope.event_id in seen:
                continue
            self._in_flight[(consumer, item.envelope.event_id)] = item
            return item.envelope, dict(item.payload)
        return None

    def ack(self, consumer: str, event_id: str) -> None:
        self._consumer_inbox.setdefault(consumer, set()).add(event_id)
        self._in_flight.pop((consumer, event_id), None)

    def nack(self, consumer: str, event_id: str, *, reason: str, retryable: bool = True) -> str:
        """Retry up to MAX_RETRIES=8 or isolate into DLQ."""
        item = self._in_flight.pop((consumer, event_id), None)
        if item is None:
            return "NOT_IN_FLIGHT"
        item.attempts += 1
        if not retryable or item.attempts >= MAX_RETRIES:
            self._dlq.append((item.envelope, reason))
            return "DLQ"
        self._seq += 1
        item.seq = self._seq
        heapq.heappush(self._queue, item)
        return "RETRIED"

    @property
    def dlq_items(self) -> list[tuple[EventEnvelope, str]]:
        return list(self._dlq)

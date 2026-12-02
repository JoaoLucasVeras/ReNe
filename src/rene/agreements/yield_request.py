"""Extension: ego request that the rear peer open a larger gap (enable_yield_request).

Same send / retry / acknowledge pattern as RevisionSession, but addressed to the rear peer
only. The rear peer changes its yielding from the moment it receives the request; the ego
knows the request took effect only once the acknowledgement arrives.
"""

from math import inf, isfinite

from rene.agreements.communication import PEERS

REAR = PEERS[1]


class YieldRequestSession:
    def __init__(self, bus, agreement_id, retry_s=0.1, timeout_s=1.0):
        if not all(isfinite(value) and value > 0 for value in (retry_s, timeout_s)):
            raise ValueError("yield request retry and timeout must be finite and positive")
        self.bus, self.agreement_id = bus, agreement_id
        self.retry_s, self.timeout_s = retry_s, timeout_s
        self.state = "idle"
        self.next_retry_s = self.deadline_s = inf
        self.token = None
        self.requested_at_s = None
        self.received_at_s = None  # Rear peer received it (physics truth).
        self.acknowledged_at_s = None  # Ego received the acknowledgement (ego knowledge).

    @property
    def requested(self) -> bool:
        return self.requested_at_s is not None

    def request(self, now):
        if self.requested:
            return
        self.requested_at_s = now
        self.token = f"{self.agreement_id}:yield:{now:.9f}"
        self.state = "pending"
        self.next_retry_s, self.deadline_s = now, now + self.timeout_s
        self.bus.log("yield_requested", now)

    def release(self, now):
        """Cancellation ends the request; the rear peer's release handles the physics."""
        if self.state == "pending":
            self.state = "aborted"
            self.next_retry_s = self.deadline_s = inf
            self.bus.log("yield_request_aborted", now)

    def receive(self, message):
        at = message.delivery_at_s
        if message.agreement_id != self.agreement_id or message.payload.get("token") != self.token:
            self.bus.log("ignored_yield", at, message)
            return
        to_rear = message.sender == "ramp" and message.receiver == REAR
        if message.kind == "yield_request" and to_rear:
            if self.received_at_s is None and self.state == "pending":
                self.received_at_s = at
                self.bus.log("yield_received", at, message)
            self.bus.send(
                sender=REAR,
                receiver="ramp",
                kind="yield_ack",
                agreement_id=self.agreement_id,
                revision=0,
                time_s=at,
                payload={"token": self.token},
            )
        elif message.kind == "yield_ack" and message.sender == REAR and message.receiver == "ramp":
            if self.acknowledged_at_s is None and self.received_at_s is not None:
                self.acknowledged_at_s = at
                self.state = "acknowledged"
                self.next_retry_s = self.deadline_s = inf
                self.bus.log("yield_acknowledged", at, message)
        else:
            self.bus.log("ignored_yield", at, message)

    def tick(self, now):
        if self.state != "pending":
            return
        if now >= self.deadline_s - 1e-9:
            self.state = "expired"
            self.bus.log("yield_request_expired", self.deadline_s)
            self.next_retry_s = self.deadline_s = inf
        elif now >= self.next_retry_s - 1e-9:
            self.bus.send(
                sender="ramp",
                receiver=REAR,
                kind="yield_request",
                agreement_id=self.agreement_id,
                revision=0,
                time_s=self.next_retry_s,
                payload={"token": self.token},
            )
            self.next_retry_s += self.retry_s

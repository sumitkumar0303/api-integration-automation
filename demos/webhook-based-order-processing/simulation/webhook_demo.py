"""Offline reference model: no server, persistence, network, real orders or secrets."""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import re
import secrets
from pathlib import Path
from typing import Any

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
MAX_BODY = 65536
FRESHNESS = 300
MAX_ATTEMPTS = 3
MAX_WAIT = 60
RETRYABLE = {408, 429, 500, 502, 503, 504}
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}")
DEMO_NOW = 1760000000  # Fixed illustrative UTC time for deterministic fixtures.


class InvalidOrder(Exception):
    pass


class APIError(Exception):
    def __init__(self, status: int, retry_after: int | None = None):
        self.status = status
        self.retry_after = retry_after
        super().__init__(f"HTTP {status}")


def encode(event: dict) -> bytes:
    return json.dumps(event, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sign(secret: bytes, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret, timestamp.encode("ascii") + b"." + body, hashlib.sha256).hexdigest()


def strict_pairs(pairs: list[tuple[str, Any]]) -> dict:
    result: dict = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate_json_key")
        result[k] = v
    return result


def reject_constant(value: str) -> None:
    raise ValueError("nonstandard_json_constant")


def identifier(value: Any) -> bool:
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def integer(value: Any, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def normalize(order: Any) -> dict:
    if not isinstance(order, dict):
        raise InvalidOrder("missing_or_invalid_order")
    if not identifier(order.get("order_id")):
        raise InvalidOrder("invalid_order_id")
    if order.get("payment_status") not in ("paid", "pending"):
        raise InvalidOrder("unsupported_payment_status")
    if order.get("currency") != "USD":
        raise InvalidOrder("unsupported_currency")
    if not integer(order.get("total_minor"), 1, 100000000):
        raise InvalidOrder("invalid_total")
    items = order.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 100:
        raise InvalidOrder("invalid_items")
    clean = []
    skus: set[str] = set()
    for item in items:
        if not isinstance(item, dict) or not identifier(item.get("sku")):
            raise InvalidOrder("invalid_sku")
        sku = item["sku"]
        if sku in skus:
            raise InvalidOrder("duplicate_sku")
        skus.add(sku)
        if not integer(item.get("quantity"), 1, 1000):
            raise InvalidOrder("invalid_quantity")
        if not integer(item.get("unit_price_minor"), 0, 100000000):
            raise InvalidOrder("invalid_unit_price")
        clean.append({k: item[k] for k in ("sku", "quantity", "unit_price_minor")})
    if sum(i["quantity"] * i["unit_price_minor"] for i in clean) != order["total_minor"]:
        raise InvalidOrder("inconsistent_total")
    return {
        "order_id": order["order_id"], "payment_status": order["payment_status"],
        "currency": order["currency"], "total_minor": order["total_minor"],
        "items": sorted(clean, key=lambda i: i["sku"]),
    }


class MockDownstream:
    """Replay-safe operations; faults can occur before or after committed effect."""
    def __init__(self, faults: dict | None = None, after_commit_faults: dict | None = None):
        self.faults = {k: list(v) for k, v in (faults or {}).items()}
        self.after_commit_faults = {k: list(v) for k, v in (after_commit_faults or {}).items()}
        self.effects: dict[str, dict] = {}
        self.calls: list[str] = []

    def perform(self, key: str, action: str, payload: dict) -> None:
        self.calls.append(key)
        failure = self.faults.get(key, [])
        if failure:
            raise failure.pop(0)
        effect = {"action": action, "payload": copy.deepcopy(payload)}
        if key in self.effects:
            if self.effects[key] != effect:
                raise APIError(409)
            return
        self.effects[key] = effect
        failure = self.after_commit_faults.get(key, [])
        if failure:
            raise failure.pop(0)


class Workflow:
    """Single-process fake durable intake and worker; concurrency is not modeled."""
    def __init__(self, secret: bytes, downstream: MockDownstream | None = None):
        if not secret:
            raise ValueError("secret must be nonempty")
        self.secret = secret
        self.downstream = downstream if downstream is not None else MockDownstream()
        self.events: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}
        self.receipts: list[dict] = []
        self.retry_delays: list[int] = []

    def _receipt(self, status: int, outcome: str, event_id: str | None = None) -> dict:
        result = {"status": status, "outcome": outcome}
        if event_id is not None:
            result["event_id"] = event_id
        self.receipts.append(result)
        return copy.deepcopy(result)

    def receive(self, body: bytes, timestamp: str, signature: str, now: int) -> dict:
        if len(body) > MAX_BODY:
            return self._receipt(413, "body_too_large")
        if not isinstance(timestamp, str) or not re.fullmatch(r"[0-9]{1,12}", timestamp):
            return self._receipt(401, "invalid_timestamp")
        if abs(now - int(timestamp)) > FRESHNESS:
            return self._receipt(401, "stale_timestamp")
        if not isinstance(signature, str) or not re.fullmatch(r"sha256=[0-9a-f]{64}", signature):
            return self._receipt(401, "invalid_signature")
        if not hmac.compare_digest(sign(self.secret, timestamp, body), signature):
            return self._receipt(401, "invalid_signature")
        try:
            event = json.loads(body.decode("utf-8"), object_pairs_hook=strict_pairs,
                               parse_constant=reject_constant)
        except (ValueError, UnicodeError, RecursionError):
            return self._receipt(400, "invalid_json")
        if not isinstance(event, dict) or not identifier(event.get("event_id")):
            return self._receipt(400, "invalid_envelope")
        if event.get("event_type") != "order.created":
            return self._receipt(422, "unsupported_event_type")
        event_id = event["event_id"]
        digest = hashlib.sha256(body).hexdigest()
        existing = self.events.get(event_id)
        if existing is not None:
            if existing["digest"] == digest:
                return self._receipt(200, "duplicate_event", event_id)
            return self._receipt(409, "event_id_conflict", event_id)
        # In production, atomic durable write and enqueue/outbox before acknowledgement.
        self.events[event_id] = {
            "digest": digest, "event": event, "state": "accepted",
            "route": None, "checkpoints": [], "error": None, "worker_runs": 0,
        }
        return self._receipt(202, "accepted", event_id)

    def _perform(self, job: dict, key: str, action: str, payload: dict) -> None:
        if key in job["checkpoints"]:
            return
        waited = 0
        for attempt in range(MAX_ATTEMPTS):
            try:
                self.downstream.perform(key, action, payload)
                job["checkpoints"].append(key)
                return
            except APIError as exc:
                if exc.status not in RETRYABLE or attempt == MAX_ATTEMPTS - 1:
                    raise
                delay = max(0, exc.retry_after) if exc.retry_after is not None else 2 ** attempt
                if waited + delay > MAX_WAIT:
                    raise
                waited += delay
                self.retry_delays.append(delay)
        raise AssertionError("unreachable")

    def _review(self, job: dict, event_id: str, reason: str) -> None:
        job["route"] = "manual_review"
        self._perform(job, f"event:{event_id}:review", "manual_review",
                      {"event_id": event_id, "reason": reason})

    def process(self, event_id: str) -> str:
        job = self.events[event_id]
        if job["state"] not in ("accepted", "deferred"):
            return job["state"]
        job["state"] = "processing"
        job["worker_runs"] += 1
        job["error"] = None
        try:
            try:
                order = normalize(job["event"].get("order"))
            except InvalidOrder as exc:
                self._review(job, event_id, str(exc))
            else:
                order_id = order["order_id"]
                owner = self.orders.get(order_id)
                if owner is not None and owner["event_id"] != event_id:
                    if owner["snapshot"] == order:
                        job["route"] = "duplicate_order"
                    else:
                        self._review(job, event_id, "conflicting_order_snapshot")
                else:
                    if owner is None:
                        self.orders[order_id] = {"event_id": event_id, "snapshot": copy.deepcopy(order)}
                    prefix = f"order:{order_id}:"
                    if order["payment_status"] == "paid":
                        job["route"] = "paid"
                        payload = {k: order[k] for k in ("order_id", "currency", "total_minor", "items")}
                        self._perform(job, prefix + "fulfillment", "fulfillment", payload)
                        self._perform(job, prefix + "status", "record_status",
                                      {"order_id": order_id, "status": "fulfillment_submitted"})
                        self._perform(job, prefix + "notification", "notification",
                                      {"order_id": order_id, "message_type": "fulfillment_submitted"})
                    else:
                        job["route"] = "pending"
                        self._perform(job, prefix + "status", "record_status",
                                      {"order_id": order_id, "status": "pending_payment"})
                        self._perform(job, prefix + "follow_up", "payment_follow_up",
                                      {"order_id": order_id, "reason": "pending_payment"})
            job["state"] = "completed"
        except APIError as exc:
            job["state"] = "deferred" if exc.status in RETRYABLE else "failed"
            job["error"] = str(exc)
        return job["state"]

    def summary(self) -> dict:
        return {
            "mode": "offline_simulation",
            "receipts": copy.deepcopy(self.receipts),
            "events": {k: {field: copy.deepcopy(v[field]) for field in
                          ("state", "route", "checkpoints", "error", "worker_runs")}
                       for k, v in self.events.items()},
            "simulated_retry_delays_seconds": list(self.retry_delays),
            "downstream_effects": copy.deepcopy(self.downstream.effects),
        }


def load_events() -> list[dict]:
    return json.loads((SAMPLES / "events.json").read_text(encoding="utf-8"))


def baseline() -> dict:
    secret = secrets.token_bytes(32)  # Temporary key; never written or printed.
    flow = Workflow(secret)
    ts = str(DEMO_NOW)
    inputs = load_events()
    for event in inputs:
        body = encode(event)
        flow.receive(body, ts, sign(secret, ts, body), DEMO_NOW)
    body = encode(inputs[0])
    flow.receive(body, ts, sign(secret, ts, body), DEMO_NOW)
    flow.receive(body + b" ", ts, sign(secret, ts, body), DEMO_NOW)
    for event_id in list(flow.events):
        flow.process(event_id)
    return flow.summary()


if __name__ == "__main__":
    print(json.dumps(baseline(), indent=2))

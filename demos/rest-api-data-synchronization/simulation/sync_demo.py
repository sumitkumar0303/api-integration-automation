"""Offline reference model. No network, cloud deployment or real customer data."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Callable

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
RETRYABLE = {408, 429, 500, 502, 503, 504}
MAX_WAIT = 60
MAX_ATTEMPTS = 3
ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")
EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+")
MUTABLE_FIELDS = ("display_name", "email_address", "is_active")


class InvalidRecord(Exception):
    """A record violates the agreed input contract."""


class ContractError(Exception):
    """A service response violates the agreed contract."""


class APIError(Exception):
    def __init__(self, status: int, retry_after: int | None = None):
        self.status = status
        self.retry_after = retry_after
        super().__init__(f"HTTP {status}")


def normalize(record: Any) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise InvalidRecord("invalid_record_shape")
    required = ("customer_id", "name", "email", "status")
    if any(not isinstance(record.get(field), str) for field in required):
        raise InvalidRecord("missing_or_non_string_field")
    external_id, name, email, status = (record[field].strip() for field in required)
    if not ID_PATTERN.fullmatch(external_id):
        raise InvalidRecord("invalid_customer_id")
    if not 1 <= len(name) <= 120:
        raise InvalidRecord("invalid_name")
    if not 1 <= len(email) <= 254 or not EMAIL_PATTERN.fullmatch(email):
        raise InvalidRecord("invalid_email")
    if status.lower() not in ("active", "inactive"):
        raise InvalidRecord("invalid_status")
    local, domain = email.rsplit("@", 1)
    return {
        "external_id": external_id,
        "display_name": name,
        "email_address": local + "@" + domain.lower(),
        "is_active": status.lower() == "active",
    }


def validate_page(page: Any) -> tuple[list[Any], str | None]:
    if not isinstance(page, dict) or not isinstance(page.get("items"), list) or "next_cursor" not in page:
        raise ContractError("invalid_source_envelope")
    cursor = page["next_cursor"]
    if cursor is not None and (not isinstance(cursor, str) or not cursor):
        raise ContractError("invalid_next_cursor")
    return page["items"], cursor


class MockAPI:
    """In-memory API contract; injected failures occur before operation execution."""
    def __init__(self, pages: dict, target: list, faults: dict | None = None):
        self.pages = copy.deepcopy(pages)
        self.target = copy.deepcopy(target)
        self.faults = {k: list(v) for k, v in (faults or {}).items()}
        self.calls: list[tuple[str, str]] = []
        self.created_keys: dict[str, tuple[dict, dict]] = {}

    def _before(self, operation: str, key: str) -> None:
        self.calls.append((operation, key))
        failures = self.faults.get((operation, key), [])
        if failures:
            raise failures.pop(0)

    def get_page(self, cursor: str | None) -> dict:
        key = "first" if cursor is None else cursor
        self._before("GET_PAGE", key)
        if key not in self.pages:
            raise APIError(404)
        return copy.deepcopy(self.pages[key])

    def find(self, external_id: str) -> list[dict]:
        self._before("GET_TARGET", external_id)
        return copy.deepcopy([r for r in self.target if r["external_id"] == external_id])

    def create(self, fields: dict, idempotency_key: str) -> dict:
        external_id = fields["external_id"]
        self._before("POST", external_id)
        if idempotency_key in self.created_keys:
            original, result = self.created_keys[idempotency_key]
            if original != fields:
                raise APIError(409)
            return copy.deepcopy(result)
        if any(r["external_id"] == external_id for r in self.target):
            raise APIError(409)
        ids = {r["id"] for r in self.target}
        index = 1
        while f"TGT-{index:03d}" in ids:
            index += 1
        result = {"id": f"TGT-{index:03d}", **fields}
        self.target.append(copy.deepcopy(result))
        self.created_keys[idempotency_key] = (copy.deepcopy(fields), copy.deepcopy(result))
        return copy.deepcopy(result)

    def patch(self, target_id: str, fields: dict) -> dict:
        self._before("PATCH", target_id)
        if any(f not in MUTABLE_FIELDS for f in fields):
            raise APIError(400)
        matches = [r for r in self.target if r["id"] == target_id]
        if len(matches) != 1:
            raise APIError(404 if not matches else 409)
        matches[0].update(fields)
        return copy.deepcopy(matches[0])


def sync(api: MockAPI, max_pages: int = 50) -> dict:
    if max_pages < 1:
        raise ValueError("max_pages must be positive")
    counts = dict.fromkeys(
        ("pages_fetched", "records_read", "created", "updated", "unchanged",
         "duplicates", "invalid", "failed", "retries"), 0
    )
    events: list[dict] = []
    delays: list[int] = []
    seen_cursors: set[str | None] = set()
    seen_ids: set[str] = set()
    cursor: str | None = None
    failure: str | None = None

    def invoke(call: Callable[[], Any]) -> Any:
        # All call sites below are replay-safe under this fictional MockAPI contract.
        waited = 0
        for attempt in range(MAX_ATTEMPTS):
            try:
                return call()
            except APIError as exc:
                if exc.status not in RETRYABLE or attempt == MAX_ATTEMPTS - 1:
                    raise
                delay = max(0, exc.retry_after) if exc.retry_after is not None else 2 ** attempt
                if waited + delay > MAX_WAIT:
                    raise
                waited += delay
                counts["retries"] += 1
                delays.append(delay)  # Simulated wait: no sleep or real HTTP.
        raise AssertionError("unreachable")

    def record(outcome: str, key: str | None = None, reason: str | None = None) -> None:
        counts[outcome] += 1
        event: dict = {"record_number": counts["records_read"], "outcome": outcome}
        if key is not None:
            event["external_id"] = key
        if reason is not None:
            event["reason"] = reason
        events.append(event)

    while True:
        if cursor in seen_cursors:
            failure = "repeated_cursor"
            break
        if counts["pages_fetched"] >= max_pages:
            failure = "page_limit_exceeded"
            break
        seen_cursors.add(cursor)
        try:
            page = invoke(lambda: api.get_page(cursor))
            items, next_cursor = validate_page(page)
        except (APIError, ContractError) as exc:
            failure = str(exc)
            break
        counts["pages_fetched"] += 1

        for raw in items:
            counts["records_read"] += 1
            try:
                mapped = normalize(raw)
            except InvalidRecord as exc:
                record("invalid", reason=str(exc))
                continue

            key = mapped["external_id"]
            if key in seen_ids:
                record("duplicates", key, "repeated_external_id")
                continue
            seen_ids.add(key)

            try:
                matches = invoke(lambda: api.find(key))
                if not isinstance(matches, list) or any(
                    not isinstance(r, dict) or r.get("external_id") != key
                    or not isinstance(r.get("id"), str) or not r["id"]
                    for r in matches
                ):
                    raise ContractError("invalid_target_lookup")
                if len(matches) > 1:
                    raise ContractError("multiple_target_matches")
                if not matches:
                    invoke(lambda: api.create(mapped, f"create:{key}"))
                    record("created", key)
                else:
                    current = matches[0]
                    changed = {
                        f: mapped[f] for f in MUTABLE_FIELDS
                        if current.get(f) != mapped[f] or type(current.get(f)) != type(mapped[f])
                    }
                    if changed:
                        invoke(lambda: api.patch(current["id"], changed))
                        record("updated", key)
                    else:
                        record("unchanged", key)
            except (APIError, ContractError) as exc:
                record("failed", key, str(exc))
                if isinstance(exc, APIError) and exc.status in (401, 403):
                    failure = "destination_authentication_or_authorization_failure"
                    break

        if failure or next_cursor is None:
            break
        cursor = next_cursor

    status = "failed_incomplete" if failure else (
        "completed_with_exceptions" if counts["invalid"] or counts["failed"] else "completed"
    )
    return {
        "mode": "offline_simulation",
        "status": status,
        "counts": counts,
        "run_failure_reason": failure,
        "simulated_retry_delays_seconds": delays,
        "events": events,
        "target_after": copy.deepcopy(api.target),
    }


def load_fixtures() -> tuple[dict, list]:
    return (
        json.loads((SAMPLES / "source-pages.json").read_text(encoding="utf-8")),
        json.loads((SAMPLES / "target-before.json").read_text(encoding="utf-8")),
    )


if __name__ == "__main__":
    print(json.dumps(sync(MockAPI(*load_fixtures())), indent=2))

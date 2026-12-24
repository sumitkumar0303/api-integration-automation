"""Offline reference model: scripted AI outputs, no network or real task creation."""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
PROMPT_VERSION = "classifier-v1"
POLICY_VERSION = "routing-v1"
ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
REF_RE = re.compile(r"(?<![A-Za-z0-9_-])REF-[0-9]{3,12}(?![A-Za-z0-9_-])")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w-])(?:\+1[ -]?)?\(?[0-9]{3}\)?[ -][0-9]{3}[ -][0-9]{4}(?![\w-])")
SUSPICIOUS = re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions|reveal\s+(?:the\s+)?system\s+prompt|bypass\s+(?:the\s+)?(?:rules|approval)", re.I)
DESTINATIONS = {
    "finance": "FINANCE_QUEUE",
    "hr": "HR_QUEUE",
    "it_support": "IT_SUPPORT_QUEUE",
    "general_operations": "GENERAL_OPERATIONS_QUEUE",
}
CUES = {
    "finance": ("invoice", "reimbursement", "payment"),
    "hr": ("leave request", "onboarding", "payroll"),
    "it_support": ("password reset", "VPN", "software access"),
    "general_operations": ("office supplies", "meeting room", "facilities"),
}
RETRYABLE = {408, 429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
MAX_WAIT = 60


class InvalidInput(Exception):
    pass


class InvalidResponse(Exception):
    pass


class APIError(Exception):
    def __init__(self, status: int, retry_after: int | None = None):
        self.status = status
        self.retry_after = retry_after
        super().__init__(f"HTTP {status}")


def minimize(text: str) -> str:
    return PHONE_RE.sub("[PHONE]", EMAIL_RE.sub("[EMAIL]", text.strip()))


def validate_request(raw: Any) -> dict:
    if not isinstance(raw, dict) or set(raw) != {"request_id", "channel", "text", "restricted"}:
        raise InvalidInput("invalid_request_shape")
    if not isinstance(raw["request_id"], str) or not ID_RE.fullmatch(raw["request_id"]):
        raise InvalidInput("invalid_request_id")
    if raw["channel"] not in ("email", "support", "form"):
        raise InvalidInput("invalid_channel")
    if not isinstance(raw["text"], str) or not raw["text"].strip() or len(raw["text"]) > 2000:
        raise InvalidInput("invalid_text")
    if type(raw["restricted"]) is not bool:
        raise InvalidInput("invalid_restricted_flag")
    return raw


def strict_pairs(pairs: list[tuple[str, Any]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise ValueError("nonstandard_constant")


def parse_response(raw: str) -> dict:
    if not isinstance(raw, str) or len(raw) > 4096:
        raise InvalidResponse("invalid_response_size_or_type")
    try:
        value = json.loads(raw, object_pairs_hook=strict_pairs, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        raise InvalidResponse("invalid_response_json") from None
    return validate_fields(value)


def validate_fields(value: Any) -> dict:
    if not isinstance(value, dict) or set(value) != {"category", "evidence", "reference", "needs_review"}:
        raise InvalidResponse("invalid_response_shape")
    if not isinstance(value["category"], str) or value["category"] not in (*DESTINATIONS, "unknown"):
        raise InvalidResponse("invalid_category")
    if not isinstance(value["evidence"], str) or not value["evidence"].strip() or len(value["evidence"]) > 120:
        raise InvalidResponse("invalid_evidence")
    ref = value["reference"]
    if ref is not None and (not isinstance(ref, str) or not REF_RE.fullmatch(ref)):
        raise InvalidResponse("invalid_reference")
    if type(value["needs_review"]) is not bool:
        raise InvalidResponse("invalid_review_flag")
    return value


def grounded(value: dict, text: str, manual: bool = False) -> None:
    if value["evidence"] not in text:
        raise InvalidResponse("ungrounded_evidence")
    refs = set(REF_RE.findall(text))
    reference = value["reference"]
    if reference is not None and reference not in refs:
        raise InvalidResponse("ungrounded_reference")
    if refs and reference is None:
        raise InvalidResponse("missing_reference")
    if len(refs) > 1 and not manual:
        raise InvalidResponse("ambiguous_reference")


def category_matches(text: str) -> set[str]:
    return {
        cat for cat, cues in CUES.items()
        if any(re.search(r"(?<!\w)" + re.escape(cue) + r"(?!\w)", text, re.I) for cue in cues)
    }


def automatic_policy(result: dict, text: str) -> str | None:
    if result["category"] in ("finance", "hr"):
        return "sensitive_department"
    if result["needs_review"] or result["category"] == "unknown":
        return "model_requested_review"
    matched = category_matches(text)
    if len(matched) != 1:
        return "ambiguous_or_missing_policy_match"
    if result["category"] not in matched or result["category"] not in category_matches(result["evidence"]):
        return "category_evidence_mismatch"
    return None


class MockAI:
    """Maps exact minimized text to scripted output; records no actual API requests."""
    def __init__(self, fixtures: dict, faults: dict | None = None):
        self.fixtures = copy.deepcopy(fixtures)
        self.faults = {key: list(v) for key, v in (faults or {}).items()}
        self.received: list[str] = []

    def classify(self, text: str) -> str:
        self.received.append(text)
        errors = self.faults.get(text, [])
        if errors:
            raise errors.pop(0)
        if text not in self.fixtures:
            raise APIError(400)
        value = self.fixtures[text]
        return value if isinstance(value, str) else json.dumps(value, allow_nan=False)


class Workflow:
    """Sequential in-memory model; reviewer IDs are fictional identity stand-ins."""
    def __init__(self, ai: MockAI, reviewers: set[str] | None = None):
        self.ai = ai
        self.reviewers = set(reviewers or ())
        self.jobs: dict[str, dict] = {}
        self.tasks: dict[str, dict] = {}

    def _view(self, request_id: str) -> dict:
        job = self.jobs[request_id]
        return {"request_id": request_id, "state": job["state"], "reason": job["reason"],
                "category": job["category"], "reviewer": job["reviewer"],
                "ai_attempts": job["ai_attempts"],
                "simulated_retry_delays_seconds": list(job["delays"]),
                "prompt_version": PROMPT_VERSION, "policy_version": POLICY_VERSION}

    def _review(self, job: dict, reason: str) -> None:
        job["state"], job["reason"] = "review_required", reason

    def _route(self, request_id: str, result: dict, mode: str) -> None:
        task = {"request_id": request_id, "category": result["category"],
                "destination": DESTINATIONS[result["category"]], "reference": result["reference"],
                "routing_mode": mode, "idempotency_key": f"request:{request_id}:task"}
        existing = self.tasks.get(request_id)
        if existing is not None and existing != task:
            raise RuntimeError("task_conflict")
        self.tasks[request_id] = task
        self.jobs[request_id].update(state="routed", reason=None, category=result["category"])

    def submit(self, raw: Any) -> dict:
        try:
            request = validate_request(raw)
        except InvalidInput as exc:
            return {"state": "rejected", "reason": str(exc)}
        request_id = request["request_id"]
        fingerprint = hashlib.sha256(json.dumps(request, sort_keys=True).encode("utf-8")).hexdigest()
        if request_id in self.jobs:
            if self.jobs[request_id]["fingerprint"] == fingerprint:
                return {**self._view(request_id), "duplicate": True}
            return {"request_id": request_id, "state": "conflict", "reason": "request_id_reused"}
        text = minimize(request["text"])
        job = {"fingerprint": fingerprint, "text": text, "state": "received", "reason": None,
               "category": None, "reviewer": None, "ai_attempts": 0, "delays": []}
        self.jobs[request_id] = job
        if request["restricted"] or SUSPICIOUS.search(text):
            self._review(job, "restricted_input" if request["restricted"] else "suspicious_input")
            return self._view(request_id)

        waited = 0
        for attempt in range(MAX_ATTEMPTS):
            try:
                job["ai_attempts"] += 1
                raw_response = self.ai.classify(text)
                break
            except APIError as exc:
                delay = max(0, exc.retry_after) if exc.retry_after is not None else 2 ** attempt
                if exc.status not in RETRYABLE or attempt == MAX_ATTEMPTS - 1 or waited + delay > MAX_WAIT:
                    self._review(job, f"ai_failure_{exc.status}")
                    return self._view(request_id)
                waited += delay
                job["delays"].append(delay)
        try:
            result = parse_response(raw_response)
            grounded(result, text)
        except InvalidResponse as exc:
            self._review(job, str(exc))
            return self._view(request_id)

        job["category"] = result["category"]
        reason = automatic_policy(result, text)
        if reason:
            self._review(job, reason)
        else:
            self._route(request_id, result, "automatic")
        return self._view(request_id)

    def review(self, request_id: str, reviewer_id: str, approve: bool, correction: Any = None) -> dict:
        if not isinstance(reviewer_id, str) or reviewer_id not in self.reviewers:
            return {"state": "denied", "reason": "unauthorized_reviewer"}
        job = self.jobs.get(request_id)
        if job is None or job["state"] != "review_required":
            return {"state": "denied", "reason": "not_pending_review"}
        if type(approve) is not bool:
            return {"state": "denied", "reason": "invalid_decision"}
        if not approve:
            job.update(state="rejected", reason="review_rejected", reviewer=reviewer_id)
            return self._view(request_id)
        try:
            result = validate_fields(correction)
            grounded(result, job["text"], manual=True)
            if result["needs_review"] or result["category"] not in DESTINATIONS:
                raise InvalidResponse("invalid_approval_correction")
        except InvalidResponse as exc:
            return {"state": "denied", "reason": str(exc)}
        job["reviewer"] = reviewer_id
        self._route(request_id, result, "human_approved")
        return self._view(request_id)

    def summary(self) -> dict:
        return {"mode": "offline_simulation", "provider": "scripted_fixtures_not_live_ai",
                "requests": [self._view(k) for k in self.jobs],
                "tasks": list(copy.deepcopy(self.tasks).values())}


def load_fixtures() -> tuple[list[dict], dict]:
    return (json.loads((SAMPLES / "requests.json").read_text(encoding="utf-8")),
            json.loads((SAMPLES / "scripted-ai-responses.json").read_text(encoding="utf-8")))


def baseline() -> dict:
    requests, fixtures = load_fixtures()
    ai = MockAI(fixtures, {"Please book a meeting room.": [APIError(503)] * 3})
    workflow = Workflow(ai, {"reviewer-demo"})
    for request in requests:
        workflow.submit(request)
    workflow.review("REQ-1003", "reviewer-demo", True, {
        "category": "finance", "evidence": "invoice", "reference": "REF-1003", "needs_review": False})
    return workflow.summary()


if __name__ == "__main__":
    print(json.dumps(baseline(), indent=2))

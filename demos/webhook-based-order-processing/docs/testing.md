# Testing & Acceptance

## Executed offline verification

All 23 automated Python unit tests passed locally when preparing this portfolio package. They verify the included reference model, not real HTTP, Microsoft Power Automate, e-commerce, fulfillment or notification systems.

Run from the repository root:

```bash
python -m unittest discover -s demos/webhook-based-order-processing/simulation -p "test_*.py" -v
```

| Scenario group | Offline evidence |
| --- | --- |
| Baseline and paid order | Signed events accepted; paid route creates three simulated effects in order. |
| Pending payment | Pending status and follow-up only; no fulfillment. |
| Invalid order | Bad total, missing order or boolean quantity results in a manual review. |
| Event duplicate and conflict | Exact duplicate acknowledged; ID reuse with changed bytes conflicts without overwrite. |
| Order duplicate and conflict | Identical snapshot under new event ID skipped; conflicting snapshot goes to review. |
| Signature validation | Tampering, wrong secret, stale and future timestamps rejected. |
| Request validation | Oversize body, malformed/duplicate-key/NaN JSON, missing identifier and unsupported type rejected. |
| Rate limiting | Simulated Retry-After honored within wait budget; excessive wait defers. |
| Ambiguous response | Injected failure after a committed fulfillment replays stable key without duplicate effect. |
| Checkpoint resume | Retry exhaustion stops dependent actions; resumed work skips confirmed effect. |
| Permanent failure | No blind retry or dependent action. |
| Sanitized summary | Does not include the signing key, signature, digest or raw event object. |

Baseline output: [offline-run-result.json](../samples/offline-run-result.json). Five deliveries include three new events, one duplicate and one tampered request. The three accepted routes are paid, pending and manual review, with six simulated downstream effects (3 + 2 + 1). Example payloads are fictional; production logs should contain minimal identifiers and outcomes, not operational payloads.

## Proposed cloud acceptance tests (not executed)

| ID | Scenario | Acceptance criteria |
| --- | --- | --- |
| CT-01 | Provider signature and raw payload | Real signed fixtures pass; altered bytes, wrong signing secret or invalid freshness fail. |
| CT-02 | Durable acknowledgement | Storage/outbox failure is not acknowledged as accepted; provider retries follow documented contract. |
| CT-03 | Atomic event claim | Concurrent duplicate deliveries/worker starts cause only one processing claim and no duplicate jobs. |
| CT-04 | Paid order | Real sandbox fulfillment records one submission; downstream status and notification match. |
| CT-05 | Pending order | No fulfillment occurs; follow-up is created once. |
| CT-06 | Invalid order | Authorized review record created; no fulfillment. |
| CT-07 | Two event IDs for same order | Same snapshot does not duplicate downstream effects; conflicting snapshot is reviewed. |
| CT-08 | Lost success response | Downstream idempotency or reconciliation prevents repeated fulfillment/notification. |
| CT-09 | Transient failures | Retry respects provider limits; exhausted attempts defer safely. |
| CT-10 | Permanent failure | Stop dependent actions; operator can review and reconcile. |
| CT-11 | Restart after checkpoint | Durable worker resumes from confirmed steps, reconciles ambiguous writes, and releases/reclaims leases correctly. |
| CT-12 | Secure configuration | Rotate secrets, restrict service access, inspect run history and audit retention; sensitive data absent from logs. |

Capture sanitized provider delivery evidence, cloud run outcomes, idempotency/concurrency checks and authorized owner acceptance before describing a live integration as tested. Do not publish real order data, access tokens, endpoints or merchant identifiers.

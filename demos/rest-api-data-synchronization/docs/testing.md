# Testing & Acceptance

## Executed offline checks

The Python reference model is provided with an automated unittest suite. Run it from the repository root:

```bash
python -m unittest discover -s demos/rest-api-data-synchronization/simulation -p "test_*.py" -v
```

Package validation: all 15 tests passed locally against the included fictional fixtures. No cloud flow, external HTTP endpoint, or actual CRM was tested.

| Test | Expected offline behavior |
| --- | --- |
| Baseline | Two pages; five records; one create, update, unchanged, duplicate and invalid each. |
| Rerun | Same three valid unique customers remain; no further create/update. |
| Rate limiting | Simulated 429 with Retry-After 4 records a four-second wait and recovers. |
| Exhausted source retries | Second page fails after bounded retries; summary remains incomplete. |
| Wait budget | Retry-After above wait cap stops without retrying. |
| Invalid write (422) | Isolate record failure; remaining records continue. |
| Replay-safe POST retry | Simulated 503 before creation recovers without duplicate. |
| Idempotent POST replay | The same key and payload return the original created record. |
| Non-unique destination lookup | No PATCH to either conflicting destination record. |
| Repeated cursor | Stop instead of looping indefinitely. |
| Page cap | Incomplete result if the source still has pages past cap. |
| Malformed envelope | Stop before processing records. |
| Auth failure | Stop further destination requests; no retry with same credentials. |
| Malformed individual item | Mark invalid and continue valid items. |
| Audit content | Event entries omit payload and email values. |

The generated [offline-run-result.json](../samples/offline-run-result.json) is the baseline output of the reference model. It includes fictional destination data for inspection; in a real workflow the audit log should not include destination payloads.

## Proposed Power Automate acceptance tests (not executed)

| ID | Scenario | Acceptance criteria |
| --- | --- | --- |
| CT-01 | Scheduled run and authentication | Flow triggers in sandbox with authorized connections; secrets do not appear in run history or logs. |
| CT-02 | Multiple source pages | All pages are processed in order, including an empty page with a valid next cursor; loop ends at null. |
| CT-03 | New and changed customer | Exactly one new target record; existing target fields updated; unchanged records not written. |
| CT-04 | Replay same snapshot | No duplicate creations and no unnecessary PATCH calls. |
| CT-05 | Invalid individual record | One sanitized exception; other valid records still synchronize. |
| CT-06 | Repeat cursor or page cap | Fail as incomplete; no unbounded loop. |
| CT-07 | Throttling and transient errors | Respect real provider Retry-After; bounded retries with correct run status. |
| CT-08 | POST accepted but response lost | Same idempotency key reconciles to a single record; otherwise exact lookup is required before another write. |
| CT-09 | Conflict or simultaneous target edit | Enforce unique external ID; avoid unsafe overwrites; re-read or defer on conflict. |
| CT-10 | Unauthorized request | No retry with unchanged credentials; notify responsible owner. |
| CT-11 | Unreachable source mid-run | Partial results are distinguishable from completed synchronization; subsequent run safely reconciles. |
| CT-12 | Logging and permissions | Counters reconcile to processed records, audit payload excludes secrets and personal fields, approved roles can access logs. |

## Evidence checklist for a real deployment

Capture the authorized sandbox flow definition, sanitized run history, target before/after counts, duplicate replay evidence, exceptions and owner acceptance. Do not publish live customer data, tenant identifiers, secrets or provider credentials in GitHub. Keep this demo labeled as illustrative until cloud acceptance tests are executed and reviewed.

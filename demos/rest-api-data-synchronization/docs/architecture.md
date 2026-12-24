# Solution Architecture

## Business context and boundaries

The source CRM is authoritative for the selected profile fields. The destination has its own internal customer ID and a unique external customer ID. A scheduled one-way synchronization is appropriate where periodic updates are acceptable and deletion propagation is not required.

The diagram in the demo README illustrates the proposed Power Automate orchestration; it is not a deployment screenshot.

## Workflow sequence

1. Start a scheduled run; generate a correlation ID and initialize counters and cursor.
2. Fetch a source page using the configured HTTPS base URI and optional opaque cursor.
3. Validate the envelope (`items` array and nullable `next_cursor`).
4. Process customers sequentially. Validate and normalize each record. Invalid records are logged and skipped.
5. Keep a set of valid external IDs already encountered in the run. For repeated IDs, log a duplicate and skip subsequent entries; the first valid occurrence wins.
6. Look up the destination by exact external ID. No match means create; one match means compare mapped fields and patch changed fields only; multiple matches are a data-integrity exception.
7. Continue until the cursor is null. Repeated cursors, page limit exhaustion, invalid response envelopes or unrecoverable source API failures stop pagination and mark the run failed/incomplete.
8. Record counters and outcome. Any invalid or failed record produces a completed-with-exceptions status when pagination finishes.

## Data and control paths

```mermaid
flowchart LR
    A[Recurrence] --> B[GET source page]
    B --> C[Envelope validation]
    C --> D[Validate customer]
    D -->|Invalid| E[Log exception]
    D -->|Valid| F[Check duplicate ID]
    F -->|Already seen| G[Skip duplicate]
    F -->|New ID| H[GET target by external ID]
    H -->|No match| I[POST target]
    H -->|One match| J[Compare mapped fields]
    H -->|Multiple matches| E
    J -->|Different| K[PATCH target]
    J -->|Same| L[Skip unchanged]
    I --> M[Record outcome]
    K --> M
    L --> M
    E --> M
    G --> M
    M --> N{More records?}
    N -->|Yes| D
    N -->|No| O{Next cursor?}
    O -->|Yes| B
    O -->|No| P[Run summary]
    B -. source failure .-> Q[Fail and log incomplete run]
    C -. invalid envelope .-> Q
    O -. repeated cursor or page cap .-> Q
    I -. exhausted retries or write failure .-> E
    K -. exhausted retries or write failure .-> E
```

## Reliability decisions

| Concern | Proposed safeguard |
| --- | --- |
| Repeated runs | Match exact immutable external ID; destination enforces uniqueness. |
| Duplicate pages/records | Track cursors and valid customer IDs per run; cap page fetches. |
| Concurrent modification | Sequential flow and target uniqueness; use optimistic concurrency (ETag/If-Match) if supported before production. |
| POST retries | Require supported idempotency keys and uniqueness; retry the same key only. Without support, reconcile ambiguous writes using exact lookup before any further write. |
| PATCH retries | Use absolute field values, not increments; confirm endpoint is safe to replay and use concurrency controls when available. |
| Rate limits | Respect Retry-After when supplied; otherwise bounded backoff. Stop when attempts or wait budget is exhausted. |
| Partial failure | Isolate per-customer validation/write errors; continue other rows. A source page failure terminates the run as incomplete and the next full run safely reconciles records. |
| Data exposure | Store credentials outside the repo; secure sensitive action inputs/outputs and log only minimal metadata. |

The offline model uses three attempts, a 1/2-second simulated backoff, and a 60-second simulated wait cap. These values demonstrate behavior and are not production sizing recommendations.

## Observability

Record run ID, start/end time, pages fetched, records read, create/update/unchanged/duplicate/invalid/failure counts, retry count and run status. Per-record log entries should capture a correlation ID, an approved opaque identifier, operation, outcome and a sanitized reason. Never persist raw headers, tokens, full payloads or personal fields. Protect log access and apply retention policies.

## Production readiness gates

Confirm source pagination consistency (snapshot or stable ordering), destination unique-key enforcement and idempotency contract, least-privilege permissions, data residency and retention, limits and licensing, API failure behavior, run ownership, and acceptance tests in a non-production environment. No cloud tenant or actual CRM deployment was used for this portfolio package.

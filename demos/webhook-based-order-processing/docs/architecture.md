# Solution Architecture

## Trust boundary and responsibilities

The public webhook receiver is a separate secure API gateway/service, not an assumption that Power Automate directly verifies arbitrary provider signatures. It verifies raw request bytes using the provider's documented signing rules, enforces freshness and size limits, rejects unsupported event types, and commits accepted events to durable storage before returning 2xx. Never trust a caller-supplied "verified" boolean.

The Power Automate workflow is an internal authorized worker that processes durable event references. Its trigger may be an approved queue/storage connector or an authorized internal endpoint; the exact pattern depends on the tenant and provider.

```mermaid
flowchart LR
    A[E-commerce webhook] --> B[Secure receiver]
    B --> C{Signature and envelope valid?}
    C -->|No| D[Reject and log minimal metadata]
    C -->|Yes| E[Atomic durable event intake]
    E -->|New| F[Queue event reference]
    E -->|Same ID and digest| G[Acknowledge duplicate]
    E -->|Same ID different digest| H[Conflict alert]
    F --> I[Authorized Power Automate worker]
    I --> J{Order valid and unique?}
    J -->|Invalid or conflict| K[Exception and manual review]
    J -->|Duplicate order| L[Skip duplicate]
    J -->|Valid| M{Payment status}
    M -->|Paid| N[Fulfillment API]
    N --> O[Update business record]
    O --> P[Send notification]
    M -->|Pending| Q[Record pending]
    Q --> R[Payment follow-up]
    K --> S[Checkpoint and audit outcome]
    L --> S
    P --> S
    R --> S
    N -. transient failure .-> T[Bounded retry or deferred queue]
    O -. failure .-> T
    P -. failure .-> T
```

## State and idempotency

Use a durable unique key such as merchant_id + event_id. Store payload digest, receipt time, state, attempt counters, worker lease, routing result and completed action checkpoints. The sample is single-merchant, so event ID alone identifies the event locally. An exact duplicate (same event ID and same raw-body SHA-256 digest) gets acknowledged without a new job. A validly signed event that reuses the ID with different bytes is a conflict; investigate rather than overwrite.

Use a second unique key for merchant_id + order_id. The first valid order-created snapshot owns the order. A subsequent identical normalized order snapshot under a new event ID is skipped unless original processing is incomplete; in that case defer to the original job and do not create duplicate work. A conflicting snapshot goes to manual review. Status changes require distinct provider event types and ordering rules, outside this demo.

| State | Meaning |
| --- | --- |
| accepted | Event committed and eligible for worker claim |
| processing | Worker owns active claim |
| completed | Route actions confirmed (including duplicate skip/manual review) |
| deferred | Eligible transient retries exhausted; requires controlled requeue |
| failed | Permanent or unsafe failure requires operator review |

Production should publish work transactionally (e.g., durable event row and outbox, or queue with verified atomic deduplication); use conditional claims/leases, checkpoint successful actions, and reconcile ambiguous writes. Downstream systems must explicitly support stable operation idempotency keys or reliable reconciliation; event deduplication alone does not guarantee exactly-once side effects. For emails/notifications without replay-safe APIs, reconcile via a durable dispatch record and do not blindly retry ambiguous outcomes.

## Security and reliability

- Enforce HTTPS, request size limits, secret rotation, freshness, constant-time signature comparison and rate limits at intake.
- Compute the signature using original raw bytes, not reserialized JSON.
- Persist accepted events before 2xx; duplicates still require valid authentication and freshness.
- Avoid carrying raw signature, secret, customer information or payment details into run history and logs.
- Retry only eligible transient failures using bounded backoff and provider Retry-After where supported. Do not automatically resend an unsafe or unconfirmed write.
- Keep manual review separate from fulfillment. Failed steps must not trigger subsequent dependent actions.
- Maintain a protected audit trail keyed by opaque IDs and operation outcomes; monitor queue age, duplicate conflicts, failures and deferred jobs.

The in-memory simulation models these transitions without a network, persistence, queue concurrency, OAuth or real SLA. Its retry delays are recorded rather than slept. Full production controls must be implemented and tested in an authorized environment.

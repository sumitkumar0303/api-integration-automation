# Illustrative API Contract

All hosts, headers, event types and endpoint behavior below describe a fictional provider. Use the real provider's official webhook and downstream contracts when deploying; do not assume these header names or exact signing scheme apply to Shopify, WooCommerce or another vendor.

## Webhook intake

`POST https://webhook-gateway.example/v1/order-events`

Example headers:

```http
Content-Type: application/json
X-Event-Timestamp: <Unix seconds>
X-Event-Signature: sha256=<hex HMAC>
```

Fictional signing algorithm: HMAC-SHA256 with the configured secret over ASCII timestamp + a literal period + exact raw JSON body bytes. Compare the expected hexadecimal digest using a constant-time comparison. Timestamp must be within 300 seconds of a trusted current UTC clock; reject malformed or excessively large bodies (demo limit 64 KiB). Use per-merchant secret resolution and rotation in production. Do not put secret values in the repo.

See [sample events](../samples/events.json) for fictional payloads.

| Response | Meaning |
| --- | --- |
| 202 | New trusted event durably accepted (simulation: in-memory only) |
| 200 | Exact event duplicate; no new processing |
| 400 | Malformed JSON or invalid event envelope |
| 401 | Missing, malformed, invalid or stale signature |
| 409 | Authenticated event ID reused with different raw-body digest |
| 413 | Request too large |
| 422 | Unsupported event type |
| 503 | Production storage unavailable; no acknowledgement before persistence |

The reference model returns these status values without running an HTTP server; 503 intake storage failure is a proposed production case only.

## Downstream (internal, fictional)

| Method | Path | Use |
| --- | --- | --- |
| POST | `https://fulfillment.example/v1/orders` | Submit paid order |
| PUT | `https://records.example/v1/orders/{order_id}` | Record current demo status |
| POST | `https://notifications.example/v1/messages` | Notify after fulfillment and record update |
| POST | `https://tasks.example/v1/follow-ups` | Create pending-payment follow-up |
| POST | `https://exceptions.example/v1/reviews` | Create exception/manual-review entry |

Example fulfillment request:

```json
{
  "order_id": "ORD-2001",
  "currency": "USD",
  "total_minor": 12900,
  "items": [{"sku": "DEMO-001", "quantity": 2, "unit_price_minor": 6450}]
}
```

Use authorization resolved through an approved connection or secret manager. Stable operation keys (e.g., `order:ORD-2001:fulfillment`, scoped further by merchant in production) accompany replay-safe operations. Exception keys use the event ID. Downstream services must bind keys atomically to the operation and payload and return the original result on same-key replay; a same-key different-payload request is a conflict. The offline mock implements this contract.

### Error policy

- Accept documented success status/body per endpoint, checkpoint only confirmed successful actions.
- Handle timeout, 408, 429, 500, 502, 503 and 504 with bounded retries only when operation replay is safe. Respect Retry-After and defer when wait/attempt budget is exceeded.
- For 400/422, log invalid request; 401/403 require credential/permission remediation; 409/412 require reconciliation. Do not blindly retry unchanged inputs.
- Requeue deferred work with the original event and stable keys; avoid replay of completed steps. Permanent failures require operator resolution.

Actual provider status codes, request signing, retry policy, transport and response semantics are production integration requirements, not verified endpoints.

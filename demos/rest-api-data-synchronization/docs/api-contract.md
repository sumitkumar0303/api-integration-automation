# Illustrative REST API Contract

These endpoints are fictional and use reserved `.example` hostnames. Replace them only with approved sandbox API endpoints and contracts. HTTPS is assumed, and bearer tokens are represented by placeholders, not real credentials.

## Source API

`GET https://source-crm.example/v1/customers?limit=100&cursor=<opaque-cursor>`

- Omit the cursor parameter on the first request.
- Encode the cursor as a query parameter; never treat source data as a URL.
- Source pages contain an `items` array and a nullable `next_cursor`.
- A null cursor means completion. Empty pages with a new cursor are allowed.
- The cursor is opaque and must remain within the configured endpoint.

Example response: [samples/source-pages.json](../samples/source-pages.json), page entry `first`:

```json
{
  "items": [
    {
      "customer_id": "CUST-1001",
      "name": "Northwind Demo",
      "email": "ops@northwind.example",
      "status": "active"
    }
  ],
  "next_cursor": "page-2"
}
```

The snippet shows the shape; the linked fixture contains the full test dataset.

## Destination API

| Method | Example path | Contract |
| --- | --- | --- |
| GET | `/v1/customers?external_id=CUST-1001` | 200 with `{"items":[...]}`; 0 or 1 match expected. |
| POST | `/v1/customers` | 201 with the created record (or replay per API contract). |
| PATCH | `/v1/customers/{id}` | 200 with the updated record or 204 if the provider documents empty success. |

Base URI: `https://target-app.example`

Header examples:

```http
Authorization: Bearer <securely-resolved-token>
Accept: application/json
Content-Type: application/json
Idempotency-Key: create:CUST-1002
```

The Idempotency-Key header applies to POST only, and is a fictional target contract requirement here. Do not assume a real provider supports this exact header. The real target must atomically enforce external ID uniqueness. Use the target internal ID for PATCH and URL-encode it.

Sample create request:

```json
{
  "external_id": "CUST-1002",
  "display_name": "Fabrikam Demo",
  "email_address": "admin@fabrikam.example",
  "is_active": true
}
```

Sample PATCH request for a changed existing customer:

```json
{
  "display_name": "Northwind Demo",
  "email_address": "ops@northwind.example"
}
```

### Status handling

| HTTP status | Handling |
| --- | --- |
| 200, 201, 204 | Accept only the expected success status for the specific operation. Validate response structure when a body is required. |
| 400, 422 | Invalid request/record; log sanitized error; no blind retry. |
| 401, 403 | Authentication/authorization issue; notify owner, stop further calls where appropriate; do not retry unchanged credentials. |
| 404 | Reconcile stale target ID; no blind PATCH retry. |
| 409, 412 | Conflict or precondition failure; re-read exact identifier and resolve or defer; do not overwrite blindly. |
| 429 | Bounded retry respecting Retry-After; stop/defer if delay exceeds wait budget. |
| 408, 500, 502, 503, 504 / timeout | Retry only replay-safe requests, bounded; ambiguous writes require idempotency or reconciliation. |
| Other | Log and classify per provider documentation. |

The in-memory reference simulator represents a subset of these contracts, not an HTTP server. It models selected retry codes and sanitized record outcomes; HTTP transport, OAuth, ETags, real rate limits, status/body checks and provider-specific conflict handling must be verified against actual APIs.

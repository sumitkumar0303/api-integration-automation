# Routing Rules & Field Mapping

## Event envelope

| Field | Rule |
| --- | --- |
| event_id | Required opaque string; 1–64 letters/digits/hyphen/underscore |
| event_type | Exactly order.created |
| order | Validated independently by the worker; missing or malformed order routes to review |

## Order validation

| Source field | Validation and mapping |
| --- | --- |
| order_id | Required stable opaque identifier (1–64 letters/digits/hyphen/underscore) |
| payment_status | Exactly paid or pending; other values go to review |
| currency | USD only for this illustrative contract |
| total_minor | Positive integer minor units; maximum 100,000,000; no floats or booleans |
| items | Nonempty array (maximum 100) |
| items[].sku | Stable SKU, same identifier format; unique within order |
| items[].quantity | Integer, 1–1000; no booleans |
| items[].unit_price_minor | Nonnegative integer, max 100,000,000; no booleans |

For this simplified contract, total_minor must equal the sum of quantity × unit_price_minor. Tax, shipping and discounts are intentionally out of scope. In a real store, validate using the provider's precise pricing model and authoritative source data; never blindly trust a client-controlled payment claim. The webhook is assumed to come from the authorized merchant service.

Extra fields are ignored; item order is normalized by SKU for comparing different event IDs concerning the same order. No payment card details, shipping information or customer contact data are included.

## Conditional routes

| Route | Actions (in order) |
| --- | --- |
| Paid and valid | Fulfillment submission → status record (fulfillment_submitted) → notification |
| Pending and valid | Status record (pending_payment) → payment follow-up |
| Invalid or conflicting order | Manual-review exception keyed by event ID; no fulfillment |
| Duplicate exact event | Acknowledge; do not create new work |
| Same order/same normalized snapshot, different event ID | Skip; original event remains responsible for processing |

A later paid snapshot for a pending order is not automatically processed as a second order.created event. Real payment lifecycle events require a distinct versioned contract, transition rules and ordering safeguards.

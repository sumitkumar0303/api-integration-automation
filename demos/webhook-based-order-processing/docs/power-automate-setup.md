# Power Automate Cloud — Proposed Build Guide

This guide describes a manual implementation, not an importable flow. Confirm the tenant's connectors, licensing, DLP policy, queue technology, authentication and provider capabilities before implementation.

## 1. Configure secure intake outside the flow

Use an approved gateway or server-side receiver that can access raw bytes and securely resolve the signing secret. Implement the real provider contract, body-size limit, timestamp/freshness validation, constant-time comparison, and envelope validation before forwarding work.

Register the public endpoint with the provider in its sandbox. Persist each accepted event with unique event ID and body digest, status and an outbox/queue reference in a durable transaction. Acknowledge only after the event is durable. On a storage failure return a retryable error; exact duplicates do not create additional jobs. Alert on same-ID/different-body reuse.

Protect the internal storage/trigger with least-privilege credentials. Power Automate must not consume arbitrary unauthenticated events or trust a user-provided verification flag.

## 2. Build the internal worker flow

Create cloud flow `Demo - Webhook Order Processing` with an approved queue/storage trigger or authorized internal request. Retrieve the event by reference rather than supplying the public callback URL as a validation boundary.

Suggested durable fields: MerchantId, EventId, BodyDigest, ProcessingState, ClaimUntil, AttemptCount, OrderId, Route, CompletedActions, LastSanitizedError, UpdatedUtc.

1. Atomically claim an accepted/deferred job using storage-side conditional update and lease; ensure only one worker owns it. Skip completed jobs. Restrict concurrency to one for initial sandbox tests; this is not a substitute for uniqueness/atomic claims.
2. Retrieve verified JSON internally; Parse JSON against the [event envelope schema](../schemas/event.schema.json). Validate order separately against the [order schema](../schemas/order.schema.json) plus aggregate/uniqueness rules.
3. Invalid order: create idempotent exception record and route for manual review, then checkpoint completion.
4. Atomically reserve the merchant/order identity using storage unique constraint; compare normalized snapshot if already reserved. Same order and snapshot: skip duplicate work; conflicting snapshot: manual review.
5. Switch/condition on payment_status. Use the routes in [routing-and-mapping.md](routing-and-mapping.md).
6. Use an HTTP action or approved connector for downstream actions. Encode path segments and resolve credentials from approved secure configuration. Use stable operation keys when supported; check response and checkpoint each confirmed effect before starting the next dependent action.
7. Create a summary and finalize event state. Release worker lease, persist sanitized error details and notify support if failed or deferred.

Example expression patterns, using illustrative action names:

```text
body('Parse_event')?['event_id']
body('Parse_event')?['order']?['payment_status']
uriComponent(outputs('Validated_order_ID'))
```

Use expressions only after validating types. Compute money in integer minor units with explicit limits. For a production implementation, use a validated helper/service or appropriate secure actions for normalization, aggregate checks and atomic storage operations rather than relying on a non-atomic flow variable.

## 3. Error paths and retries

Use Try/Catch scopes and configure run-after for failed/timed-out actions. Configure bounded retries for replay-safe API calls or explicit retry scopes if Retry-After and budget require custom logic. Do not stack retry loops. Never blindly retry an API without idempotency or reconciliation for uncertain writes.

On exhausted transient failure: checkpoint known effects, mark deferred, and place work into controlled requeue or operator queue. On permanent failure: mark failed and route to operator; ensure subsequent dependent actions do not run. Recover by original event ID and operation key. Manual review records themselves require idempotency.

Apply secure inputs/outputs to actions carrying sensitive data; inspect dependent run-history exposure and audit retention. Keep raw signature, secret and personal data out of logs. Use protected storage access and appropriate monitoring.

## 4. Acceptance

Execute [cloud acceptance tests](testing.md) in an authorized sandbox before enabling a production webhook. Confirm real provider signatures, atomic storage/claim behavior, replay after crash, notification deduplication, concurrency, throttling and failure recovery. The included reference simulation does not validate these production infrastructure properties.

## Microsoft documentation

- [Use robust error handling](https://learn.microsoft.com/en-us/power-automate/guidance/coding-guidelines/error-handling)
- [Secure data used in cloud flows](https://learn.microsoft.com/en-us/power-automate/guidance/coding-guidelines/use-secure-inputs-outputs-triggers)
- [Expression cookbook for cloud flows](https://learn.microsoft.com/en-us/power-automate/expression-cookbook)

# Power Automate Cloud — Proposed Setup Guide

**This is a manual build guide, not an importable flow export.** No connection, tenant, credential or cloud run is included. Actual designer settings vary by environment and connector. Check licensing for HTTP actions/custom connectors, DLP policies and the API provider's requirements before building.

## 1. Prerequisites

- Authorized non-production Power Platform environment and flow owner.
- Test source and target APIs compatible with the illustrative contract, or an approved mock service reachable from the cloud.
- Read-only source credentials and least-privilege target read/create/update credentials.
- Target uniqueness and idempotent-create support confirmed.
- Approved audit log destination and retention policy.

Configure source/target base URIs as environment configuration. Use approved connection authentication/secret management, not hardcoded tokens. Turn on secure inputs/outputs where sensitive values pass; review downstream run-history exposure too.

## 2. Initialize the scheduled flow

Create a scheduled cloud flow named `Demo - REST API Customer Synchronization`. Set Recurrence to a business-approved interval (example: hourly). Configure one active run where supported and keep record processing sequential.

Initialize these variables:

| Name | Type | Initial value |
| --- | --- | --- |
| Cursor | String | empty |
| Complete | Boolean | false |
| SeenCursors | Array | [] |
| SeenCustomerIds | Array | [] |
| PagesFetched | Integer | 0 |
| RecordsRead, Created, Updated, Unchanged, Duplicates, Invalid, Failed, Retries | Integer (each) | 0 |
| MaxPages | Integer | 50 |
| FatalFailure | Boolean | false |

Use a separate run ID and UTC start timestamp. The initial empty Cursor means the first request (no cursor query parameter); only set Complete when the response's cursor is null.

## 3. Retrieve and validate each page

Add a bounded Do until loop ending on Complete or FatalFailure (also configure suitable loop count/time limits).

- Before each fetch, check the page cap and reject a cursor already in SeenCursors. Add nonempty cursors to SeenCursors.
- HTTP GET the configured source endpoint; append an encoded cursor only when nonempty. Set Accept to application/json.
- In a page Try scope, handle successful HTTP response and Parse JSON with [source-page.schema.json](../schemas/source-page.schema.json). Adapt the schema to the Parse JSON dialect accepted by the designer; the envelope intentionally leaves item properties unconstrained so bad records can be isolated instead of rejecting the whole page.
- Validate the cursor is null or a nonempty string; mark invalid envelopes fatal. Increment PagesFetched only after successful envelope validation.
- Apply to each over the parsed `items` array sequentially.
- After the page's records finish, set Complete if next_cursor is null; otherwise assign Cursor and proceed.
- Configure a Catch scope using run-after for failure and timeout. Log page-level failure and set FatalFailure when recovery is exhausted. After loop exit, treat a limit/timeout without Complete as incomplete, not success.

Example Power Automate expression patterns, using illustrative action names:

```text
body('Parse_source_page')?['items']
body('Parse_source_page')?['next_cursor']
contains(variables('SeenCustomerIds'), outputs('Normalized_ID'))
uriComponent(variables('Cursor'))
```

If the HTTP output is already an object, don't double-parse it with the json() expression.

## 4. Process individual records

Use a per-customer Try scope followed by Catch configured for failure/timeout. Increment RecordsRead once per item.

1. Validate the individual record's shape, required strings, field lengths, allowed statuses and identifier/email format before using them. Parse JSON per record using [customer.schema.json](../schemas/customer.schema.json) where appropriate; use additional conditions or a validated helper for business rules. Do not cast malformed values to strings just to pass validation.
2. Normalize fields according to [field mapping](field-mapping.md).
3. If the normalized external ID is in SeenCustomerIds, increment Duplicates and skip. Otherwise append the ID.
4. GET the destination endpoint by exact encoded external ID. Validate the response envelope and count the matches.
5. Zero matches: POST mapped fields, including external_id, with the supported stable idempotency key. Increment Created only after confirmed success.
6. One match: confirm the external ID and target ID; compare mapped fields. If identical, increment Unchanged. If changed, build a body containing only changed values; PATCH by encoded target ID, then increment Updated on confirmed success.
7. More than one match: treat as integrity failure without writing. Route to record exception logging.

Make validation and duplicate paths mutually exclusive with writes. For invalid records increment Invalid and log a sanitized reason. Catch other record failures, increment Failed exactly once, and continue other rows unless the error indicates systemic authentication/configuration failure (then abort and log incomplete run).

## 5. Configure retries and error handling

Use action retry settings for safe requests where supported, or an explicit bounded retry scope with tracked attempts when Retry-After and replay safety need custom treatment. Avoid layered retry policies that multiply attempts.

- Read requests: retry eligible network/transient/429 failures; respect Retry-After.
- POST: retry only if the real destination guarantees idempotency for the same key, or reconcile ambiguous writes before proceeding.
- PATCH: retry only verified replay-safe absolute updates, accounting for optimistic concurrency if available.
- Permanent failures: log without blind retry.
- Log sanitized metadata in an approved audit store; do not log headers or customer fields.

Group page and record operations into scopes and configure run-after paths. If a fatal error or unfinished pagination occurs, record the summary then terminate as failed. For completed runs with isolated exceptions, report completed-with-exceptions and notify the owner according to policy.

## 6. Validate before enabling the schedule

Run the proposed cloud acceptance tests in [testing.md](testing.md), using dedicated test records and approved sandbox endpoints. Inspect the target and run summary. Run the same snapshot twice to confirm no duplicate customer creation. Confirm failure paths, data privacy, rate-limiting behavior and permissions before production approval.

## Official Microsoft implementation references

- [Run a cloud flow on a schedule](https://learn.microsoft.com/en-us/power-automate/run-scheduled-tasks)
- [Use robust error handling](https://learn.microsoft.com/en-us/power-automate/guidance/coding-guidelines/error-handling)
- [Secure data used in cloud flows](https://learn.microsoft.com/en-us/power-automate/guidance/coding-guidelines/use-secure-inputs-outputs-triggers)
- [Expression cookbook for cloud flows](https://learn.microsoft.com/en-us/power-automate/expression-cookbook)

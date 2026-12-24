# Power Automate Cloud — Proposed Setup Guide

Manual implementation guidance only; no importable flow, tenant connection or cloud run is provided. Verify licensing, connectors, DLP, data classification, provider agreement and access before building.

## 1. Authorized intake and durable state

Choose a single authorized intake adapter initially, such as an approved business forms or mailbox connector. Normalize into the [request schema](../schemas/request.schema.json). Generate a stable request ID from a trusted source identifier; do not trust a caller-supplied ID as authorization. Restrict size and allowed channels, classify sensitive content using approved organizational controls, and persist request state with a unique key plus protected fingerprint.

Use conditional claims/updates and idempotency to process once; duplicate events return the existing outcome and conflicts are logged. The simulator models sequential state only.

## 2. Prepare and screen the request

Use an approved data-minimization/redaction service or validated helper. Do not send unnecessary personal fields, attachments, instructions or credentials. If restricted, suspicious, or policy cannot safely classify the data, create a protected review item rather than sending it to the model. Do not expose raw text in telemetry. The local pattern checks are not a substitute for a real DLP or prompt-injection defense.

## 3. Call the external AI API

Create a named scope for model inference. Use HTTP or an approved connector with secure credentials; configure the provider endpoint and prompt version outside the request input. Send the trusted prompt, minimized data and provider-supported structured output schema as documented by the real provider. Do not enable model tools or provide privileged system credentials.

Set bounded request timeouts/retries for eligible transient errors, honor Retry-After, and limit usage/cost. Use run-after on failure/timeouts to set review_required with sanitized reason. No automatic task if the model call fails.

## 4. Validate response

Extract the structured result safely per the provider contract. Parse JSON against the [AI response schema](../schemas/ai-response.schema.json) adapted to the designer's supported dialect. Add independent strict validation for exact key set, types, enum, evidence substring, literal reference, maximum lengths and deterministic routing policy. Use a validated helper if necessary; merely succeeding at Parse JSON does not prove semantic correctness.

Illustrative expression patterns assuming valid parsed fields:

```text
body('Parse_AI_response')?['category']
body('Parse_AI_response')?['needs_review']
body('Parse_AI_response')?['reference']
```

Evaluate according to [routing and validation policy](routing-and-validation.md). Finance, HR, ambiguity, injection flags, malformed output and failures go to review. Automatic task creation is allowed only after all checks pass.

## 5. Human review and task creation

Create a protected review item using a vetted review channel (for example, an approval flow with access to a secure correction form). The authorized reviewer confirms a validated category and corrected grounded extraction; do not use approval text as executable instructions. Reject or await response if approval is absent, expired or unauthorized.

For validated eligible or explicitly approved requests, use a fixed Switch/lookup from category to configured departmental queue. Build the minimal business task from trusted request ID and validated fields. Never let model output specify HTTP method, endpoint, credentials, assignee identity or access level. Use a destination contract that enforces durable idempotency and reconcile ambiguous writes before retrying.

## 6. Logging and testing

Track sanitized outcomes, prompt and policy versions, review actor, task reference, retry/exception reason and timestamps in an approved store. Secure inputs/outputs for sensitive actions, review downstream run-history exposure and enforce retention.

Use Try/Catch scopes with run-after conditions, and record failures without raw prompts or API responses. Validate using the [cloud acceptance cases](testing.md) before any production activation.

## Microsoft documentation

- [Use robust error handling](https://learn.microsoft.com/en-us/power-automate/guidance/coding-guidelines/error-handling)
- [Secure data used in cloud flows](https://learn.microsoft.com/en-us/power-automate/guidance/coding-guidelines/use-secure-inputs-outputs-triggers)
- [Expression cookbook for cloud flows](https://learn.microsoft.com/en-us/power-automate/expression-cookbook)

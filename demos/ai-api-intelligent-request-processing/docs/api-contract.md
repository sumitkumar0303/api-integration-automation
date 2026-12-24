# Illustrative API Contracts

These are fictional, provider-neutral contracts using reserved .example hosts. They are not actual OpenAI, Azure AI or other vendor API formats.

## AI classification

`POST https://ai-service.example/v1/classify`

```http
Authorization: Bearer <securely-resolved-token>
Content-Type: application/json
Accept: application/json
```

Example proposed request body:

```json
{
  "prompt_version": "classifier-v1",
  "text": "VPN connection fails. Reference REF-1001.",
  "response_format": "structured_json"
}
```

A real integration must adapt the request to its provider's documented system-message, input-data and structured-output fields and send the approved response schema. Do not attach raw request ID, user details, access tokens, entire email threads or attachments to the model input unnecessarily.

Example response body (after extracting the provider-specific result):

```json
{
  "category": "it_support",
  "evidence": "VPN connection fails",
  "reference": "REF-1001",
  "needs_review": false
}
```

Strictly validate against [ai-response.schema.json](../schemas/ai-response.schema.json), reject unknown fields and apply grounding checks independently. For refusal, truncated/malformed JSON, content filtering or unexpected response shape, queue human review; never assume success based only on HTTP status.

| Status | Proposed handling |
| --- | --- |
| 200 | Validate response shape and policy before use |
| 400/401/403/422 | Permanent request, auth or permission error; manual fallback, no blind retry |
| 408/429/500/502/503/504 | Bounded retry, provider Retry-After where available, budget/cost controls |
| Other | Classify according to verified provider contract; fail closed if unknown |

The simulator does not make HTTP requests. It returns scripted raw JSON responses and injects fictional HTTP status errors. Its three attempts, 60-second total wait cap and simulated 1/2-second default backoff are demonstration parameters, not production recommendations.

## Business task API (fictional)

`POST https://tasks.example/v1/requests`

```http
Idempotency-Key: request:REQ-1001:task
```

```json
{
  "request_id": "REQ-1001",
  "category": "it_support",
  "destination": "IT_SUPPORT_QUEUE",
  "reference": "REF-1001",
  "routing_mode": "automatic"
}
```

An authorized task service enforces unique request ID, permitted category/destination mapping and stable idempotency semantics; same key/different payload conflicts. Actual destination connections are configured by administrators, never by model output. Acknowledge/create only after policy or review approval, reconcile unknown write outcomes before retrying and capture a durable task ID. Local simulation uses an in-memory task dictionary, not actual remote write idempotency or concurrent persistence.

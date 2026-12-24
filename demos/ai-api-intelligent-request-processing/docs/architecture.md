# Solution Architecture

## Trust boundaries

Capture requests from authorized business systems and assign a stable opaque identifier. Free text, attachments, model output and user-supplied classification are untrusted data. A trusted adapter supplies request channel, stable ID and policy metadata; callers cannot self-approve routing. Restrict input size, minimize external data, and route known restricted content directly to a protected review queue. Attachments and external links are out of scope.

Power Automate orchestrates the AI request, but the model only returns classification suggestions. It cannot execute tools or select an arbitrary department endpoint. An approved server-side validation helper or equivalent deterministic flow logic checks output before any business action. Human reviewers must be authenticated and authorized on a trusted review interface; the simulation uses fictional reviewer IDs, not an authentication system.

```mermaid
flowchart LR
    A[Authorized request intake] --> B[Validate and minimize]
    B --> C{Sensitive or suspicious?}
    C -->|Yes| H[Protected human review]
    C -->|No| D[External AI API]
    D --> E[Strict JSON and grounding checks]
    D -. failure .-> F[Bounded retry]
    F -->|Exhausted or permanent| H
    E --> G{Eligible by policy?}
    G -->|No| H
    G -->|Yes| I[Allowlisted department task]
    H -->|Explicit authorized approval of corrected fields| I
    H -->|Pending or rejected| J[No business action]
    I --> K[Audit outcome]
    J --> K
```

## Persistent production state

Use a durable, uniquely keyed request store with request fingerprint (prefer protected/keyed fingerprint for low-entropy sensitive content), state, versioned prompt and policy, minimal validation outcomes, review decision, and task ID. Perform atomic state transitions and conditional claims to prevent duplicate workers or concurrent approvals. Duplicate IDs with unchanged request content return the existing outcome; conflicting reuse does not overwrite the original. Task creation uses a stable idempotency key and a fixed destination mapping.

Suggested states: received, review_required, routed, rejected, failed/deferred as appropriate. In the simulator AI failures become review_required and no task is created until approval. A production system must checkpoint writes and reconcile ambiguous API results before retrying; a local dictionary does not provide durable uniqueness, concurrency or crash recovery.

## AI safety and data minimization

- Use versioned trusted system instructions and pass request text as data in a separate input field.
- Remove unnecessary signatures, contact details and unsupported attachments. The example regex redacts only selected email/phone patterns; it does not detect all PII, secrets or regulated data.
- Use data classification/DLP and provider retention/residency controls; only send approved payloads to the external service. Fail closed when policy is uncertain.
- Pre-screen selected obvious instruction-override patterns. This is a demonstration heuristic, not a comprehensive prompt-injection defense.
- Do not grant the AI tools, privileged credentials, arbitrary URL access or authorization to take actions.
- Validate the response strictly, reject extra fields, verify literal excerpt/reference grounding, and enforce a fixed allowlist and business rules independent of the AI.
- Treat the model's review flag only as a conservative escalation signal; a false flag does not authorize routing. Do not rely on model confidence scores or claim accuracy from fixture tests.
- Finance and HR always require human approval; even IT/Operations auto-routing requires exactly one deterministic category match and consistent model evidence.
- Store a minimal task reference rather than sending raw or AI-generated text to downstream teams. Full approved request content remains in the protected source/review system.

## Reliability

Call the AI API using HTTPS and approved credentials. Retry eligible transient errors/429 only with bounded attempts, time budget and cost controls; follow provider Retry-After. No further calls on permanent authorization/configuration failures without intervention. Reject malformed responses; queue a manual review rather than repeatedly asking the model to repair unsafe content. Monitor provider usage, review backlog and failures.

Record request ID, routing state, sanitized validation reason, prompt/policy versions, attempt counts, decision actor and approved destination. Protect audit data, apply retention rules and exclude raw model output, secrets and unnecessary personal data.

No tasks, emails, payments, approvals or real provider calls are performed by the local simulator.

# Input, Output Validation & Routing Policy

## Intake fields

| Field | Rule |
| --- | --- |
| request_id | Opaque identifier (1–64 ASCII letters/digits/hyphen/underscore); stable per request |
| channel | email, support or form |
| text | Nonempty string after trimming; maximum 2000 characters |
| restricted | Required Boolean from trusted intake policy; true means no AI request |

Unexpected intake fields are rejected. The simulator trims outer whitespace and replaces selected email/phone patterns with placeholders before any external inference. Full redaction and policy enforcement require an approved production DLP process.

## AI response fields

| Field | Rule |
| --- | --- |
| category | finance, hr, it_support, general_operations or unknown |
| evidence | Nonempty literal excerpt, maximum 120 characters, found exactly in minimized request text |
| reference | null or an explicit literal REF- identifier (REF- followed by 3–12 digits), present in the minimized text |
| needs_review | Boolean; true forces review |

Only these four fields are allowed. The model must not invent a reference, quote text absent from the source, emit task destinations or provide extra instructions.

## Auto-routing policy

The simulator uses these intentionally narrow keyword cues (case-insensitive whole words/phrases):

| Category | Example cues | Auto-route? |
| --- | --- | --- |
| Finance | invoice, reimbursement, payment | No — reviewer required |
| HR | leave request, onboarding, payroll | No — reviewer required |
| IT Support | password reset, VPN, software access | Yes, if all validation passes |
| General Operations | office supplies, meeting room, facilities | Yes, if all validation passes |
| Unknown | none or contradictory categories | No — reviewer required |

Auto-route only if output is structurally valid, review is false, evidence contains a cue agreeing with the sole category in the minimized text, the model category matches, and explicit reference extraction is complete and unambiguous (zero or one unique reference). A missing, ambiguous or mismatched reference requires review rather than guessing.

Before model invocation, known restricted inputs and selected high-risk markers (e.g. instruction override, prompt disclosure or bypass language) go directly to manual review. These simple rules are illustrative and do not guarantee detection of all attacks or sensitive data.

## Human review

An authorized reviewer sees the protected request and minimized text, confirms or corrects category/evidence/reference, and explicitly approves or rejects. For approval, category must be one of the four routable categories, evidence must exist in minimized source text, and an extracted reference must be grounded (if multiple references exist, the reviewer explicitly selects one). A reviewer may resolve ambiguity, override the simple keyword policy and approve Finance/HR; never grant that authority to the model. For a request with no reference, null is permitted. For rejected requests, no task is created. A review timeout remains pending or is escalated using business policy.

The local simulator only uses a mock reviewer allowlist and review state. Production must authenticate the reviewer, enforce role and request ownership, record approval, and protect against concurrent decisions.

## Task mapping

Fixed category mapping: finance → FINANCE_QUEUE; hr → HR_QUEUE; it_support → IT_SUPPORT_QUEUE; general_operations → GENERAL_OPERATIONS_QUEUE. These are fictional identifiers, not real queue addresses.

Task body: request_id, category, reference (nullable), destination and routing mode. Do not copy the original request, model evidence, generated instructions or secrets into the task. Set a stable request-scoped idempotency key and record the task outcome.

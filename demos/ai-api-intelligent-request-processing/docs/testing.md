# Testing & Acceptance

## Offline tests executed

All 31 automated unit tests passed locally while preparing this package. The reference model verifies deterministic workflow behavior with scripted AI responses; it does not assess a genuine AI model's classification accuracy, redaction recall, prompt-injection resistance or real cloud reliability.

Run from the repository root:

```bash
python -m unittest discover -s demos/ai-api-intelligent-request-processing/simulation -p "test_*.py" -v
```

| Test group | Offline verification |
| --- | --- |
| Baseline | 8 fictional requests; 2 automatic tasks, 1 human-approved task, 5 awaiting review |
| Low-risk paths | IT Support and General Operations routed only after checks |
| Sensitive categories | Finance and HR require review even if model flag is false |
| Data minimization | Selected email and phone patterns replaced before a simulated provider call |
| Review authorization | Authorized correction/approval can route; unauthorized reviewer, invalid correction, rejection and repeat approval do not |
| Grounding | Missing, ambiguous or invented references and invented evidence go to review |
| Policy validation | Ambiguous cues or category mismatch go to review; unauthorized additional output fields and wrong Boolean types rejected |
| Invalid output | Malformed JSON results in review, not a task |
| Restricted/suspicious input | Selected policy flags prevent simulated AI invocation |
| Retry | Simulated 429 retry respects delay; exhausted 503, permanent 401 and excessive wait fall back |
| Idempotency | Duplicate request does not repeat model call or task; conflicting ID does not overwrite |
| Invalid intake | Invalid type rejected before inference |
| Audit | Summary omits request text, evidence and fingerprint |

Generated output: [offline-run-result.json](../samples/offline-run-result.json). It contains simulator states and fictional task metadata, not real workflow run history or model metrics.

## Proposed cloud acceptance tests (not executed)

| ID | Scenario | Acceptance criteria |
| --- | --- | --- |
| CT-01 | Approved intake and trusted metadata | Unauthorized source rejected; stable request identifier and restricted flag are established securely |
| CT-02 | Real AI contract | Provider request/version/structured schema correct; refusal and malformed output handled without task creation |
| CT-03 | Approved evaluation dataset | Human-labeled representative categories including ambiguity; measure precision, review rate and extraction grounding against agreed thresholds before auto-routing |
| CT-04 | PII and sensitive data | Approved DLP controls block restricted data; provider request and retained logs verified to contain only permitted data |
| CT-05 | Adversarial request | Evaluate direct/indirect instruction override, multilingual variants, encoded content and misleading literal cues; no model-controlled endpoints or actions |
| CT-06 | Role permissions | Only authorized reviewers can approve corrected fields; rejected/expired/unapproved cases produce no tasks |
| CT-07 | Grounding and deterministic policy | Incorrect model category, invented evidence/reference and unrecognized output fields escalate |
| CT-08 | AI outage/rate limits | Bounded retries and fallback; track cost and do not trigger task creation on provider failure |
| CT-09 | Concurrent duplicates and task idempotency | Atomic claims and destination uniqueness prevent repeat tasks; reconcile uncertain writes |
| CT-10 | Secure task routing | Only configured queue mapping and approved minimal payload reach task service |
| CT-11 | Logging/retention | No secrets or disallowed raw data in flow history or audit; prompt/policy version and approval trace captured |
| CT-12 | Operational handoff | Reviewer escalation, backlog alerts, incident handling, secrets rotation and rollback tested |

Production model quality and security need separate evaluation and business acceptance. Do not publish actual request content, credentials, private endpoint URLs or tenant data in the portfolio.

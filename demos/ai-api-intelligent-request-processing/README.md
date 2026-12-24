# AI API Intelligent Request Processing

AI-powered classification, business data extraction and controlled workflow routing using Microsoft Power Automate.

![AI API intelligent request processing architecture](../../assets/ai-api-intelligent-request-processing-architecture.png)

## Overview

This portfolio demonstration proposes an integration between Power Automate and an external AI API to classify incoming business requests, extract an explicit reference and supporting text, validate model responses and route requests to the appropriate business team.

**Status:** Illustrative solution architecture with a locally runnable Python reference model. AI responses in the simulator are fictional, deterministic fixtures, not outputs from a live model. No real AI service, Power Automate deployment, business mailbox or task system has been connected or tested. This is not an importable Power Automate solution.

## Business scenario

A shared business inbox, support form or internal request channel may receive requests intended for Finance, Human Resources, IT Support or General Operations. The proposed workflow assists triage while keeping business decisions and authorization outside the AI model.

## Proposed workflow

| Stage | Responsibility |
| --- | --- |
| Intake | Capture authorized email, support or form request; assign a stable request ID |
| Preparation | Validate input; minimize data; pre-screen restricted and suspicious requests |
| AI API | Use a versioned prompt to classify text and extract a reference and evidence excerpt |
| Validation | Parse strict JSON; validate schema, allowed categories and grounded extracted values |
| Routing | Apply deterministic rules; auto-route only eligible unambiguous low-risk requests |
| Human review | Review sensitive, ambiguous or invalid output and explicitly approve corrected routing |
| Fallback | Retry eligible temporary AI failures; queue unresolved cases for manual handling |
| Business output | Create one allowlisted departmental task with minimal metadata |

The model cannot choose endpoints, send emails, execute tools, approve payments or create tasks. Finance and HR requests always require human approval in this demo.

## Repository contents

| Folder / file | Purpose |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | Trust boundaries, workflow and decision controls |
| [docs/api-contract.md](docs/api-contract.md) | Fictional AI API and task API contracts |
| [docs/power-automate-setup.md](docs/power-automate-setup.md) | Proposed cloud-flow build walkthrough |
| [docs/routing-and-validation.md](docs/routing-and-validation.md) | Schema, field mapping and review policy |
| [docs/testing.md](docs/testing.md) | Offline verification and proposed cloud acceptance |
| [prompts/classifier-v1.md](prompts/classifier-v1.md) | Controlled prompt configuration |
| [schemas/](schemas/) | Request and model-response JSON schemas |
| [samples/](samples/) | Fictional inputs, scripted responses and generated offline output |
| [simulation/](simulation/) | Standard-library Python reference model and tests |

## Run the offline demonstration

Requires Python 3.10+ and no third-party packages, network or API credentials. From the repository root:

```bash
python demos/ai-api-intelligent-request-processing/simulation/request_demo.py
python -m unittest discover -s demos/ai-api-intelligent-request-processing/simulation -p "test_*.py" -v
```

The simulation runs deterministic fixtures through validation, privacy screening, classification response checks, review and routing. The sample includes IT and Operations auto-routing, Finance review and approval, an ambiguous request, malformed AI output, restricted input, and an AI failure with bounded retries.

See [offline-run-result.json](samples/offline-run-result.json) for actual generated simulator output, not real AI accuracy or production performance.

## Technology and scope

Microsoft Power Automate Cloud (proposed), REST API integration, structured JSON, versioned prompts, deterministic rules, data minimization, human-in-the-loop review, idempotent task creation, retry/fallback and Python offline reference simulation.

Deployment requires approved data handling, a real AI provider and verified response contract, authenticated intake and reviewer identity, durable state, safe downstream APIs, licensing and sandbox testing. The demo does not measure model quality or provide production-grade privacy/injection detection. All data is fictional.

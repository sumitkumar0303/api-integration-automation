# Webhook-Based Order Processing

Event-driven e-commerce workflow automation using Microsoft Power Automate and secure REST API integration.

![Webhook-based order processing architecture](../../assets/webhook-based-order-processing-architecture.png)

## Overview

This portfolio demonstration proposes an event-driven workflow for receiving order-created webhooks, validating trusted events and routing orders into fulfillment, payment follow-up or manual-review processes.

**Status:** Illustrative solution architecture with a locally runnable, in-memory Python reference model. No cloud flow, deployed HTTP endpoint, live e-commerce store, or fulfillment integration has been implemented or verified. The package is not an importable Power Automate solution.

## Business scenario

An online store needs to transmit newly created orders to downstream business systems reliably. Repeated webhook deliveries must not result in repeated fulfillment or notification actions, and orders with missing information or unsettled payments need a controlled alternative path.

## Proposed workflow

| Stage | Proposed responsibility |
| --- | --- |
| Event source | E-commerce system sends signed order.created JSON event |
| Secure receiver | Verify signature over raw payload and timestamp; filter event type; validate envelope |
| Durable intake | Persist event ID, payload fingerprint and processing state before acknowledging |
| Power Automate | Obtain trusted event reference; validate order fields and check idempotency |
| Paid order | Submit fulfillment request, record status and notify |
| Pending order | Record pending status and create payment follow-up |
| Invalid order | Record exception and route to authorized manual review |
| Supporting controls | Retry eligible calls, checkpoint actions, monitor exceptions and prevent duplicate effects |

## Repository contents

| File / folder | Purpose |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | Security boundary, event lifecycle and orchestration |
| [docs/api-contract.md](docs/api-contract.md) | Fictional webhook and downstream API contracts |
| [docs/power-automate-setup.md](docs/power-automate-setup.md) | Proposed implementation walkthrough |
| [docs/routing-and-mapping.md](docs/routing-and-mapping.md) | Validation rules and routing decisions |
| [docs/testing.md](docs/testing.md) | Offline verification and proposed cloud acceptance tests |
| [schemas/](schemas/) | Event envelope and order data schemas |
| [samples/](samples/) | Fictional input events and generated offline result |
| [simulation/](simulation/) | Python reference model and automated tests |

## Run the offline demonstration

Requires Python 3.10+ and its standard library only. From the repository root:

```bash
python demos/webhook-based-order-processing/simulation/webhook_demo.py
python -m unittest discover -s demos/webhook-based-order-processing/simulation -p "test_*.py" -v
```

The reference model signs fictional payloads using a temporary in-process key, verifies them, then simulates routing and downstream actions. It models event deduplication, order-level uniqueness, checkpointing, bounded retries and idempotency keys. No real HTTP requests, emails, payments or fulfillment operations occur.

The baseline includes paid, pending and invalid orders, one duplicate delivery and one tampered signature. Its generated result is available in [samples/offline-run-result.json](samples/offline-run-result.json).

## Technology

Microsoft Power Automate Cloud (proposed), webhooks, HMAC-SHA256 (fictional signing contract), REST API, JSON, conditional orchestration, idempotency keys, durable intake design, exception handling and Python reference simulation.

## Scope and constraints

Only a single fictional merchant and immutable order-created events are modeled. Payment updates, cancellations, returns, stock allocation and financial transactions are out of scope. Production requires a provider-specific signing contract, durable event storage, atomic claims, real API idempotency, authorized sandbox connections and acceptance testing. All data in this repository is fictional.

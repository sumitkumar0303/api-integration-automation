# REST API Data Synchronization

Automated customer record integration using Microsoft Power Automate and REST APIs.

![REST API data synchronization architecture](../../assets/rest-api-data-synchronization-architecture.png)

## Overview

This portfolio demonstration describes a one-way synchronization from an external CRM API to a destination business application. A scheduled Power Automate cloud flow retrieves customer records using cursor pagination, validates and normalizes individual records, matches them by a stable external identifier, and creates or updates destination records.

**Status:** Proposed Power Automate solution architecture. The included Python simulation is runnable offline with fictional data; it is not a deployed cloud flow, an importable Power Automate solution, or evidence of a live CRM integration.

## Business scenario

A business maintains customer information in a source CRM and needs a downstream application to reflect the latest customer profile information without repetitive manual exports and imports.

### Objectives

- Read every page of source customer records.
- Map only the customer fields required by the destination.
- Create new records using POST or update changed records using PATCH.
- Prevent duplicate records through stable external identifiers and target uniqueness.
- Handle throttling, transient failures, and invalid individual records.
- Produce traceable synchronization summaries without recording credentials or customer emails in logs.

## Proposed workflow

| Stage | Proposed implementation |
| --- | --- |
| Trigger | Scheduled cloud flow (Recurrence) |
| Source retrieval | Authenticated HTTPS GET; bounded cursor pagination |
| Validation | Parse response envelope; validate each customer; normalize fields |
| Matching | Exact lookup by external customer ID |
| Decision | Create, update, skip unchanged, skip duplicate, or log exception |
| Destination | POST or PATCH with safeguards against duplicate writes |
| Monitoring | Per-record outcome and final run summary |

**Scope:** One-way full snapshot, sequential records, one active run, source-authoritative profile fields. Deletes, bidirectional synchronization, incremental checkpoints and conflict resolution are intentionally out of scope.

## Repository contents

| File / folder | Purpose |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | Solution flow, boundaries and reliability design |
| [docs/api-contract.md](docs/api-contract.md) | Fictional source and target REST API specification |
| [docs/power-automate-setup.md](docs/power-automate-setup.md) | Cloud flow implementation walkthrough |
| [docs/field-mapping.md](docs/field-mapping.md) | Source-to-target field mapping and validation |
| [docs/testing.md](docs/testing.md) | Offline checks and proposed cloud acceptance tests |
| [schemas/](schemas/) | Response envelope and individual record JSON schemas |
| [samples/](samples/) | Fictional source pages, baseline target and sample run output |
| [simulation/](simulation/) | Standard-library Python reference model and automated tests |

## Run the offline demonstration

Requires Python 3.10+; no external services, packages, tokens or network access.

From the repository root:

```bash
python demos/rest-api-data-synchronization/simulation/sync_demo.py
python -m unittest discover -s demos/rest-api-data-synchronization/simulation -p "test_*.py" -v
```

The simulation reads the included fixtures, performs in-memory matching and writes, and prints JSON outcomes. No files or real CRM records are modified. The baseline includes two pages, one changed existing record, one new record, one unchanged record, a duplicate source entry and one invalid record.

Expected first-run result: 5 records read, 1 created, 1 updated, 1 unchanged, 1 duplicate skipped and 1 invalid. The sample result is generated from the offline reference model, not Power Automate run history.

## Technology and capabilities

Microsoft Power Automate Cloud (proposed), HTTP REST integration, JSON, cursor pagination, data validation, field mapping, POST/PATCH, idempotent design, error handling, audit logging, Python offline reference simulation.

## Implementation notes

To deploy, provide real API contracts, authorized test credentials, connector/licensing approval, supported pagination and write semantics, secure configuration and a non-production environment. See the setup guide for the proposed configuration and acceptance gates.

All example systems, customer identifiers, email addresses, API hostnames and operational data are fictional. Microsoft product names identify the intended technology; this is an independent portfolio demonstration.

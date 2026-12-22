# Smart City AI Roadmap

## Implementation status

All eight milestones have local implementations. The API integration suite, migrations, production frontend build and TypeScript checks have passed. The following items remain for production release:

- Evaluate image classification, duplicate detection and forecasts on representative labeled city data.
- Deploy to an authorized staging environment and run smoke tests and monitoring checks. A local backup restore rehearsal has succeeded.

The [implementation notes](docs/implementation-notes.md) describe the actual technology decisions, model evaluation and current limitations. The [deployment guide](docs/deployment-guide.md) describes local container and production setup.

Keep one FastAPI backend and one Next.js frontend. Use PostgreSQL as the source of truth. Introduce domain modules through the existing routers and transactions, preserving versioned API behavior and existing records. Create new tables or extensions when an accepted feature needs them.

| Milestone | Depends on | Deliverables | Acceptance checks |
| --- | --- | --- | --- |
| 1. Regression baseline | Repository audit and approval | Committed Pytest integration suite, isolated PostgreSQL test setup, GitHub Actions for backend tests and frontend build, and test instructions | Empty test DB upgrades to head. Citizen, admin, and staff workflow passes. Cross-account report, photo, history, and assignment requests are denied. Existing JSON and multipart contracts pass. |
| 2. Department operations | 1 | Departments, staff membership, scoped assignment, resolution evidence, activity events, and SLA policies | Existing records survive additive migration. Cross-department access fails. Reassignment, evidence access, SLA deadlines, and concurrent updates have tests. |
| 3. Durable jobs and notifications | 1, 2 for SLA events | Persisted notifications and event outbox, retryable processing, SLA checks, and authenticated live delivery once polling is insufficient | Worker interruption and retries preserve events without duplicate user-visible effects. Delivery is scoped to authorized recipients. |
| 4. AI-assisted triage | 1, 3 for background inference | Versioned image and text analysis, confidence and human review, then summaries and explainable priority suggestions | Labeled evaluation set, documented failure cases, timeout and retry tests, and evidence that suggestions cannot change official decisions. |
| 5. Geospatial views and duplicates | 1; 2 for service areas; 4 for embeddings | Authorized map and aggregations, spatial proximity, and semantic candidate ranking. Evaluate PostGIS and pgvector against the query workload. | Known distances and boundaries match fixtures. Maps omit unauthorized details. Duplicate evaluation uses labeled similar and dissimilar pairs and includes false positives. |
| 6. Deployment and observability | 1; update after each release | Reproducible deployment, readiness checks, structured logs, metrics, backups, and rollback runbook | Staging smoke test, restore rehearsal, and verification that logs and metrics exclude private report data and secrets. |
| 7. Predictive analytics | 2, 5 and enough representative history | Workload and recurring-issue dashboards, followed by volume, resolution-time, and hotspot forecasts once data supports them | Compare predictions with simple baselines using time-based holdouts. Report error, uncertainty, and data limitations. |
| 8. Authorized city assistant | 2, 5; analytics from 7 when available | Allowlisted data tools, department document ingestion, scoped retrieval, and sourced answers using structured queries and RAG where appropriate | Test cross-role access, forbidden documents, prompt injection, missing evidence, and answer grounding. |

## First implementation milestone

The **regression baseline** uses the dedicated branch `feature/smart-city-ai-baseline`. It covers the backend test suite, test dependencies, CI workflow, and setup documentation. Verification uses an isolated PostgreSQL database. The existing API routes, schema, and user data require no changes for this milestone.

An integration test exercises the API, authorization, SQL queries, and transactions together. This project relies on PostgreSQL-specific behavior such as row locks and case-insensitive matching, so PostgreSQL gives higher fidelity for these tests than SQLite. The trade-off is a database setup step and slower checks than unit tests. Use focused unit tests for pure logic and add a small browser suite once the API baseline is stable.

## Architecture decisions to revisit as features ship

- Prefer a modular monolith with direct calls and shared transactions. Extract a service when a domain needs independent use cases or testing boundaries. Add a separate worker for long-running tasks without splitting domain ownership across services.
- Use the transactional outbox when a database change must reliably trigger a background action. Store the event alongside the change, then let a retryable worker deliver it. Evaluate Redis and Celery once scheduling or throughput justifies the operational overhead.
- Start analytics with documented SQL aggregates. Add forecasting and an assistant after the project has trustworthy historical data, permissions, and measurable evaluation criteria.

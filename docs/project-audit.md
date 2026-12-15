# Smart City AI Repository Audit

Baseline: commit `608612c` on `main`. The working tree was clean before this audit. The local PostgreSQL schema was inspected in a read-only transaction without reading citizen records.

## Current architecture

- **Frontend.** Next.js App Router, React, TypeScript, CSS, and Leaflet. The root page selects a citizen, staff, or admin view from the authenticated profile. Next.js rewrites `/api/v1/*` to FastAPI. The browser holds the 30-minute access token in tab-scoped session storage. `frontend/app/api.ts` handles JSON, multipart requests, and API errors.
- **Backend.** One FastAPI application exposes versioned routes for authentication, complaint reporting, and assignment and status changes. SQLAlchemy sessions and Pydantic contracts are shared. Authentication uses Argon2-backed password hashing and JWT bearer tokens. Authorization checks the role from the database and scopes citizen and staff queries by ownership or assignment.
- **Database.** The local PostgreSQL 18.6 database is at Alembic revision `0003`. It contains `users`, `complaints`, `complaint_updates`, `complaint_photos`, and Alembic metadata. Roles live on users, the current staff assignment lives on complaints, history references its actor and complaint, and photos are stored one per complaint. PostGIS and pgvector are absent.
- **Request flow.** A citizen creates a report with coordinates and an optional image. An admin assigns it to staff. Assigned staff move it to in progress and then resolved. Status changes and their history entries commit together, with row locks protecting concurrent workflow updates.

## Implementation inventory

| Area | State at the audited baseline | Reuse in future milestones |
| --- | --- | --- |
| Authentication and roles | Registration, login, profile, and local staff/admin provisioning. Citizen, staff, and admin checks exist. Granular permissions, department scope, session revocation, and login rate limits are absent. | Keep the authentication dependency and account model. Add permissions only when a use case requires them. |
| Citizen reporting | Submission, ownership-scoped details and history, search, category and status filters, sorting, and pagination are implemented. | Keep the API contract, validation schemas, and query scoping. |
| Staff and administration | Admin lists and assigns reports. Staff see their assignments and record progress and resolution. Notes are public to the report owner. Departments, SLA clocks, escalation, and internal notes are absent. | Reuse the status workflow and transactions. Expand ownership and audit semantics alongside departments. |
| Media | One private JPEG, PNG, or WebP input per report, normalized to JPEG. The owner, admins, and assigned staff can view it. Video, resolution evidence, and object storage are absent. | Reuse image validation and record-level authorization in an attachment module. |
| Geography | Leaflet location picker and validated coordinates exist. City-wide maps, proximity search, clustering, heatmaps, and service areas are absent. | Keep the map picker and stored coordinates. Add indexed spatial queries when needed. |
| Audit and events | Status history records actor, transition, note, and timestamp. No full audit log, durable events, delivery retries, or real-time notifications. | Keep complaint history for users. Add explicit operational events for asynchronous work. |
| AI and analytics | No CV, NLP, similarity, forecasting, summaries, model evaluation, or document assistant. | Use existing report text, photos, and lifecycle data as authorized inputs. |
| Delivery and quality | Local setup guides, a Next.js build/type check, and FastAPI liveness exist. Prior manual and one-off checks are available as context. No committed automated suite, CI workflow, deployment definition, or telemetry stack. | Turn the known workflow checks into repeatable tests and keep the existing build command. |

## Technical risks to address

1. **Regression coverage.** Workflow changes can affect existing users, records, and permission boundaries. Commit tests for both allowed and denied actions before reorganizing the code.
2. **Module boundaries.** `complaints.py` mixes API handling, queries, photo access, and persistence. `workflow.py` mixes policy, state changes, and data access. The frontend root page owns session handling and much of the citizen interface. Extract tested behavior when a new use case needs it.
3. **Production access controls.** Role checks are spread across modules. Browser-readable tokens are exposed if script injection occurs. Review consistent permission policies, session strategy, and upload request limits before a public rollout.
4. **Data model.** Status transitions are enforced in application code. The current staff assignment and status history support the demo but cannot answer department-level workload, assignment-history, or SLA questions without additional data.
5. **Operational visibility.** `/health` checks API liveness. Deployment still needs a database readiness check, structured logs with sensitive-field redaction, migration verification, and a recovery plan.

See the [upgrade roadmap](../ROADMAP.md) for dependencies and acceptance criteria.

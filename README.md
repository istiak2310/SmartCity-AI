# Smart City AI

Smart City AI is a civic reporting and operations platform with separate citizen, staff and administrator workspaces.

## Features

- Citizen registration, location-based issue reporting, private photos and short videos, follow-up notes, status history and notifications.
- Department and staff assignments, administrator report filters and category management, service areas, SLA deadlines, escalations and resolution evidence.
- Local text and image classification, semantic duplicate detection, complaint summaries, priority recommendations and administrator review.
- Role-scoped maps, issue hotspots, recurring problems, department workloads and historical forecasts.
- A city assistant backed by authorized database queries and uploaded department documents.
- Durable background jobs, live notifications, audit notes, readiness checks and request metrics.

## Run locally

Follow [backend setup](backend/README.md) to install dependencies and configure PostgreSQL. Then download the models:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.embedding_model
.\.venv\Scripts\python.exe -m app.vision
.\.venv\Scripts\python.exe -m app.local_llm
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8100
```

In a second terminal, from the backend directory:

```powershell
.\.venv\Scripts\python.exe -m app.worker
```

In a third terminal, from the frontend directory:

```powershell
$env:SMARTCITY_API_ORIGIN = 'http://127.0.0.1:8100'
npm.cmd ci
npm.cmd run dev
```

- Portal at http://localhost:3000
- API documentation at http://127.0.0.1:8100/docs
- API readiness at http://127.0.0.1:8100/ready

After first-time setup, run ` .\start-local.ps1 ` from the project root to start the local API, worker and frontend together.

Create administrator and staff accounts using the [provisioning instructions](backend/README.md#try-the-admin-and-staff-workflow). Citizen registration is available in the portal.

## Architecture and verification

Next.js and FastAPI share a versioned HTTP API. PostgreSQL stores application records, attachments, jobs and notifications. A separate worker processes durable jobs and SLA checks. AI inference runs locally using pinned ONNX model versions.

See [roadmap](ROADMAP.md), [AI and architecture notes](docs/implementation-notes.md), [backend tests](backend/README.md#run-integration-tests), and the [deployment guide](docs/deployment-guide.md) for container deployment, monitoring and backup procedures.

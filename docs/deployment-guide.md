# Smart City AI deployment guide

Smart City AI runs as a Next.js frontend, FastAPI backend, PostgreSQL database, and background worker. The backend uses three pinned local ONNX models. The worker processes durable analysis jobs and checks SLA deadlines every five seconds while idle.

## Local container deployment

Run the following with Docker Desktop active on an x86-64 machine with AVX2 support.

```powershell
.\start-compose.ps1
```

The script creates a private `.env.compose` with generated secrets and starts the four services. The first build downloads the pinned AI models. The API migration runs before the worker starts. The frontend is available at port 3000 and the API at port 8100. This Compose stack uses a separate PostgreSQL data volume.

Create an administrator and staff member by running the existing provisioning command in the API container.

```powershell
docker compose --env-file .env.compose exec api python -m app.create_worker admin admin@example.com "Administrator"
docker compose --env-file .env.compose exec api python -m app.create_worker staff staff@example.com "Staff Member"
```

## Deployment checks

- Check `/health` for API liveness and `/ready` for database connectivity.
- Run the integration suite against a fresh database and build the frontend before release.
- Keep the worker running independently. A restart releases pending database job locks and processing resumes.
- Use authenticated HTTPS in a public environment. Set the frontend build's `SMARTCITY_API_ORIGIN` to the deployed backend origin. Configure a WebSocket proxy for `/api/v1/notifications/live`. Polling remains available if the connection fails.
- Require a dedicated database credential and generated JWT signing key. Use a managed secret store.
- The authenticated administrator metrics endpoint `/metrics` exposes process-local HTTP request counters and elapsed time by route template. Application logs include request method, route template, response status and timing.

## Data backup and recovery

Use the database operator's backup tool or managed snapshot before applying production migrations. For Compose, copy a database dump to a protected host location.

```powershell
docker compose --env-file .env.compose exec -T database pg_dump -U smartcity -d smartcity -Fc -f /tmp/smartcity.dump
docker compose --env-file .env.compose cp database:/tmp/smartcity.dump ./smartcity.dump
```

Restore into a fresh test database and verify registration, report retrieval, attachments and notifications before replacing a production database. Store backups privately because they may contain user information. Retain the previous application image for rollback and use forward-compatible schema changes.

## Hosting

The API and worker need enough CPU and memory to run the local AI models. A production deployment requires selecting an authorized cloud workspace, provisioning the PostgreSQL service, and verifying the deployed domain, migration, and worker. The Dockerfiles can be used for container-backed hosting. Local container configuration does not provision cloud resources.

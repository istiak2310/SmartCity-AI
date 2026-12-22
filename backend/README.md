# Smart City AI backend

From the `backend` directory in PowerShell, create a Python virtual environment and install dependencies.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Create a local PostgreSQL database named `smartcity` owned by a dedicated application role. For example, from an administrator's `psql` session:

```sql
CREATE ROLE smartcity LOGIN;
\password smartcity
CREATE DATABASE smartcity OWNER smartcity;
```

Set `DATABASE_URL` in `.env` to match the role and database you created. Percent-encode special characters in the password for use in the URL.

Generate a signing secret and paste it into `JWT_SECRET` in `.env`. Keep the secret private.

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/health` to confirm the API responds. Applying the migration verifies the database connection separately. Open `http://127.0.0.1:8000/docs` for the interactive API documentation.

## Try the citizen workflow

1. Register a citizen with `POST /api/v1/auth/register`.
2. Sign in with `POST /api/v1/auth/login` and copy the access token. Tokens expire after 30 minutes.
3. Select **Authorize** in the interactive docs and paste the token. Use `GET /api/v1/auth/me` to check your session.
4. Submit a report with `POST /api/v1/complaints` using a title, description, category, latitude, and longitude.
5. Retrieve your reports with `GET /api/v1/complaints/my` or open one by ID with `GET /api/v1/complaints/{complaint_id}`.

The report form accepts an optional JPEG, PNG, or WebP photo up to 5 MB. Photos are resized, stripped of metadata, and stored in PostgreSQL. The report owner, admins, and assigned staff can view them. Use fictional or consented photos in the demo.

## Try the admin and staff workflow

From `backend`, apply the migrations and create one account for each role. The commands prompt for passwords.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.create_worker admin admin@example.com "Demo Admin"
.\.venv\Scripts\python.exe -m app.create_worker staff staff@example.com "Demo Staff"
```

Sign in to the frontend as the admin and assign a report. Sign in as staff, start work with a public note, then resolve the report with another note. The citizen who submitted it can see the changes by opening the report in **My Reports**.

Open **Departments** to create a department and set a staff member’s membership. In **All reports**, open a submitted report, select its department, then choose a staff member from that department. Existing assignments remain with their assigned staff when membership changes. Reports and staff can remain without a department for the original workflow.

Staff can attach an optional resolution photo when closing an in-progress task. The report owner, admins, and assigned staff can view it alongside the original photo. The status, public note, and resolution photo are saved together.

In **Manage departments**, set a resolution target of 1–720 calendar hours. A deadline starts when a report without one is assigned to a department with a target. Policy changes and reassignments preserve saved deadlines. Admins can select **Overdue only** to find open reports past their deadline.

**Notifications** lists new reports for administrators, task assignments for staff, and assignment and status updates for citizens. Each event is saved in the same transaction as its report change. The portal refreshes the unread count every 15 seconds. Users can mark individual notifications or the entire inbox as read.

## AI-assisted category suggestions

Enter a report title and description and select **Suggest category with AI**. The local English-language Naive Bayes model learns word frequencies from 50 synthetic labeled examples across five civic categories. It returns a suggestion only when it passes its score and margin thresholds. The citizen can apply it or choose a category manually. Administrators can independently analyze a saved report before assignment. Neither endpoint updates the submitted category or official workflow.

The model version is `civic-text-nb-v1`. Scores are relative model estimates and have not been calibrated on real local complaints. The held-out synthetic examples are regression checks, and a labeled field dataset is needed to measure real-world accuracy. Short, unfamiliar, mixed-category, and non-English reports may receive no suggestion or an incorrect one.

## Semantic duplicate detection

After installing the backend requirements, download the pinned MiniLM model once from the backend directory.

```powershell
.\.venv\Scripts\python.exe -m app.embedding_model
```

The model is cached in `backend/.models/minilm` and inference runs on the local CPU. The quantized ONNX model targets x86-64 systems with AVX2. The app keeps report text local during inference.

Install image and assistant models and start the background worker in a separate terminal:

```powershell
.\.venv\Scripts\python.exe -m app.vision
.\.venv\Scripts\python.exe -m app.local_llm
.\.venv\Scripts\python.exe -m app.worker
```

The worker runs image and text analysis and SLA escalation. Administrators review AI suggestions and accept or edit category and priority. The city assistant searches department documents or runs authorized read-only queries. See the [implementation notes](../docs/implementation-notes.md) for model evaluation and data requirements.

When a citizen submits a report, the duplicate check compares the draft against their own open reports within 250 meters. A likely match prompts the citizen to review or submit anyway. Admins can check a saved report against nearby open reports across citizens. The search examines the 50 closest candidates and returns up to five with cosine similarity of at least 0.70. These thresholds are an initial baseline and require evaluation against labeled field data. Results do not merge reports or alter their status.

Model source: [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), Apache 2.0 license, pinned revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`.

## Run integration tests

Create a dedicated PostgreSQL database named `smartcity_test` and grant ownership to your test database role. The test runner requires an explicit connection URL for a database whose name ends in `_test`. It applies migrations there and rolls back the data written by each test. Use a separate database from the app.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
$env:SMARTCITY_TEST_DATABASE_URL = 'postgresql+psycopg://test_role:YOUR_PASSWORD@127.0.0.1:5432/smartcity_test'
.\.venv\Scripts\python.exe -m pytest -q
```

GitHub Actions provisions a fresh PostgreSQL service for the integration suite and runs the Next.js production build in a separate job.

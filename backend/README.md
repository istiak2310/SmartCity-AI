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

In **All reports**, open **Manage departments** to create a department and set a staff member’s membership. Open a submitted report, select its department, then choose a staff member from that department. Existing assignments remain with their assigned staff when membership changes. Reports and staff can remain without a department for the original workflow.

Staff can attach an optional resolution photo when closing an in-progress task. The report owner, admins, and assigned staff can view it alongside the original photo. The status, public note, and resolution photo are saved together.

In **Manage departments**, set a resolution target of 1–720 calendar hours. A deadline starts when a report without one is assigned to a department with a target. Policy changes and reassignments preserve saved deadlines. Admins can select **Overdue only** to find open reports past their deadline.

## Run integration tests

Create a dedicated PostgreSQL database named `smartcity_test` and grant ownership to your test database role. The test runner requires an explicit connection URL for a database whose name ends in `_test`. It applies migrations there and rolls back the data written by each test. Use a separate database from the app.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
$env:SMARTCITY_TEST_DATABASE_URL = 'postgresql+psycopg://test_role:YOUR_PASSWORD@127.0.0.1:5432/smartcity_test'
.\.venv\Scripts\python.exe -m pytest -q
```

GitHub Actions provisions a fresh PostgreSQL service for the integration suite and runs the Next.js production build in a separate job.

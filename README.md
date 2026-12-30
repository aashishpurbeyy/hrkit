# hrkit

An HRM platform to manage your HR stuffs: people, departments, payroll, recruitment, user accounts and
company branding, in one place.

## Live

| | URL |
|---|---|
| Web app | _add the web Vercel project's URL here_ |
| API | https://api-hrkit.vercel.app |
| API docs (Swagger) | https://api-hrkit.vercel.app/docs |
| Health check | https://api-hrkit.vercel.app/health |

## Features

- **People**: The staff directory for everyone, full records for admins (personal, job, payroll, right-to-work and DBS details), and your own profile from the avatar in the header.
- **Departments**: department cards with headcount, people in each department, and assigning or moving people.
- **Payroll**: monthly pay runs with UK income tax, National Insurance and pension; approve and pay payslips through a (simulated) bank; summaries by department and CSV export.
- **Recruitment**: job openings, a candidate pipeline (applied → screening → interview → offer → hired), interview scheduling and hiring a candidate straight into an employee record.
- **Users & roles**: sign-in accounts, roles and suspensions, with each account linked to its employee record by email.
- **Workspace & branding**: company name, logo, icon, brand colour and sign-in page text. The brand colour themes the whole app.

### Roles

| Role | Can |
|---|---|
| Admin | Everything, including users and settings |
| HR manager | View HR records and payroll figures; run recruitment and hire |
| Payroll officer | Run payroll, approve and pay payslips |
| Recruiter | Applications, pipeline and interviews |
| Employee | The directory, departments and their own profile and payslips |

The API enforces these on every request; the web app hides what a role can't use.

## Tech stack

**API** (`api/`)

| | |
|---|---|
| Language | Python 3.15, managed with [uv](https://docs.astral.sh/uv/) |
| Framework | FastAPI (REST, OpenAPI docs at `/docs`) |
| Data | SQLAlchemy 2.1 ORM; PostgreSQL via psycopg 3 in production, SQLite locally and in tests |
| Validation | Pydantic v2, pydantic-settings for configuration |
| Auth | JWT bearer tokens (PyJWT), Argon2 password hashing (pwdlib), role-based access |
| External checks | DBS, Home Office right-to-work and bank account verification, simulated by default |
| Tests | pytest (unit and integration), Postman CLI (system tests against a real server) |

**Web app** (`web/`)

| | |
|---|---|
| Language | TypeScript |
| Framework | React 19, built with Vite |
| Routing | React Router |
| Server state | TanStack Query (cached, refreshed in the background) |
| Styling | Tailwind CSS 4, Plus Jakarta Sans |

**Hosting**

| | |
|---|---|
| API and web app | Vercel (two projects from this repo) |
| Database | PostgreSQL on [Neon](https://neon.tech) |

## Deployment

Both parts deploy to Vercel from this repository, as two projects.

**API project** (repository root)

- Vercel runs FastAPI from the entrypoint in `pyproject.toml` (`[tool.vercel] entrypoint = "api.app.main:app"`).
- Environment variables:
  - `ENVIRONMENT=production`
  - `SECRET_KEY`: a long random value, e.g. `uv run python -c "import secrets; print(secrets.token_urlsafe(64))"`
  - `DATABASE_URL`: the Neon connection string, as `postgresql+psycopg://USER:PASSWORD@HOST/DB?sslmode=require`
- Tables are created on start-up if they don't exist yet. Then create the first admin (see below) against the same `DATABASE_URL`.

**Web project** (Root Directory: `web`, framework: Vite)

- `web/vercel.json` sends `/api/*` to the API project, so the app calls the API on its own origin (no CORS needed),
  and sends every other path to `index.html` for client-side routing.
- If the API moves, update its URL in `web/vercel.json`.

With both projects connected to this GitHub repository, pushing to `main` redeploys them.

## Running locally

```bash
cp .env.example .env          # optional: leave DATABASE_URL unset for a local SQLite file (hrkit.db)
uv sync
uv run fastapi dev            # terminal 1: API on http://127.0.0.1:8000 (docs at /docs)

cd web && npm install         # first time only
npm run dev                   # terminal 2: app on http://localhost:5173
```

In development Vite forwards `/api/v1/...` to FastAPI. Set `API_PROXY_TARGET` to point it at an API on a
different address. `npm run gen:api` (with the API running) generates TypeScript types from the OpenAPI schema
into `web/src/api/schema.d.ts`.

## First admin

A new installation has no users. Create the first admin (the password is read from
`HRKIT_ADMIN_PASSWORD`, or asked for in a terminal):

```bash
uv run python -m api.app.scripts.create_admin --email admin@example.com
```

Sign in as that admin, then add everyone else from **Settings › Users & roles**.

## Tests

```bash
uv run pytest                      # unit and integration tests
uv run python tests/system/run.py  # system tests (needs the Postman CLI)
cd web && npm run build            # type-checks and builds the web app
```

The system tests start a real server configured as in production, with a fresh SQLite database,
create its first admin, and run `tests/system/hrkit.postman_collection.json` against it. Set
`SYSTEM_TEST_DATABASE_URL` to use a throwaway PostgreSQL database instead. Pass Postman options
after `--`, e.g. `-- --bail`. Server logs and run reports are written to `tests/system/reports/`.

To run the collection by hand against a server that is already running, copy
`tests/system/hrkit.postman_environment.example.json` to `hrkit.postman_environment.json`, fill in
the admin password, and run every folder in order:

```bash
postman collection run tests/system/hrkit.postman_collection.json -e tests/system/hrkit.postman_environment.json --no-report-events
```

## Project layout

```
api/app/
  core/        settings, database, security, shared schemas and errors
  modules/     one folder per area: auth (users), employees, departments, payroll,
               recruitment, integrations (external checks), workspace (branding)
  scripts/     create_admin
tests/         unit, integration and system (Postman) tests
web/src/
  pages/       one file per screen
  components/  layout, dialogs, skeletons
  api/         fetch client and types
```

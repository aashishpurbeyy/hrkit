# hrkit
An HRM platform to manage your HR stuffs.

## First admin

A new installation has no users. Create the first admin (the password is read from
`HRKIT_ADMIN_PASSWORD`, or asked for in a terminal):

```bash
uv run python -m api.app.scripts.create_admin --email admin@example.com
```

## Tests

```bash
uv run pytest                      # unit and integration tests
uv run python tests/system/run.py  # system tests (needs the Postman CLI)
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

## Web app (React)

The front end lives in `web/` (Vite + React + TypeScript, styled with Tailwind CSS). It calls the API at `/api/v1/...` on its own origin:
in development Vite forwards those calls to FastAPI, and on Vercel `web/vercel.json` rewrites them to the deployed API.

```bash
uv run fastapi dev            # terminal 1: API on http://127.0.0.1:8000
cd web && npm install         # first time only
npm run dev                   # terminal 2: app on http://localhost:5173
```

Set `API_PROXY_TARGET` to point the dev server at an API on a different address.
`npm run gen:api` (with the API running) generates TypeScript types from the OpenAPI schema into `web/src/api/schema.d.ts`.

Deploying: create a second Vercel project from this repo with **Root Directory** set to `web` (framework: Vite),
and set the API's production URL in `web/vercel.json`.

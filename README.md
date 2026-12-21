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

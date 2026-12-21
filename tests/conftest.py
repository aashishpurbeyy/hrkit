"""Shared test setup.

`api.app.core.config` and `api.app.core.database` read settings when they are first imported,
so the test environment is set here, before any test module imports the app.
"""

import os

os.environ["ENVIRONMENT"] = "test"
# Never touch the database from .env: use TEST_DATABASE_URL if given, else an in-memory SQLite database.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite://")
os.environ["EXTERNAL_SERVICES_MOCK"] = "true"

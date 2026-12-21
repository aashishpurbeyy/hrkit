"""Run the system tests: start a real server, create its first admin, run the Postman collection, stop.

    uv run python tests/system/run.py                         # fresh SQLite database each run
    uv run python tests/system/run.py -- -i "0 Setup" -i "1 Hiring"   # anything after -- goes to Postman

The server runs as in production (ENVIRONMENT=production, a random SECRET_KEY, simulated external
services). Set SYSTEM_TEST_DATABASE_URL to use PostgreSQL instead of SQLite; point it at an empty
database you can throw away. Server output goes to tests/system/reports/server.log and Postman's run
reports to tests/system/reports/. Run results stay on this machine (--no-report-events).
"""

import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COLLECTION = HERE / "hrkit.postman_collection.json"
REPORTS = HERE / "reports"
ADMIN_EMAIL = "admin@example.com"
ALLOWED_ORIGIN = "http://localhost:3000"  # the collection's CORS checks expect this origin


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_until_healthy(base_url: str, server: subprocess.Popen, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server.poll() is not None:
            sys.exit(f"The server stopped while starting (exit code {server.returncode}); see {REPORTS / 'server.log'}")
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=2) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(0.25)
    sys.exit(f"The server did not become healthy within {timeout:.0f}s; see {REPORTS / 'server.log'}")


def main(postman_args: list[str]) -> int:
    postman = shutil.which("postman")
    if postman is None:
        sys.exit("Postman CLI not found. Install it: https://learning.postman.com/docs/postman-cli/postman-cli-installation/")
    REPORTS.mkdir(exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="hrkit-system-", ignore_cleanup_errors=True) as tmp:
        database_url = os.environ.get("SYSTEM_TEST_DATABASE_URL") or f"sqlite:///{Path(tmp, 'hrkit.db').as_posix()}"
        admin_password = secrets.token_urlsafe(18)
        staff_password = secrets.token_urlsafe(18)  # for the accounts the collection creates
        env = os.environ | {
            "ENVIRONMENT": "production",
            "SECRET_KEY": secrets.token_urlsafe(64),
            "DATABASE_URL": database_url,
            "EXTERNAL_SERVICES_MOCK": "true",
            "DEBUG": "false",
            "CORS_ORIGINS": f'["{ALLOWED_ORIGIN}"]',
        }
        port = free_port()
        base_url = f"http://127.0.0.1:{port}"

        print(f"Starting HRKit on {base_url} ({'PostgreSQL' if 'postgres' in database_url else 'SQLite'})", flush=True)
        with open(REPORTS / "server.log", "w", encoding="utf-8") as log:
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "api.app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                wait_until_healthy(base_url, server)
                subprocess.run(
                    [sys.executable, "-m", "api.app.scripts.create_admin", "--email", ADMIN_EMAIL],
                    cwd=ROOT, env=env | {"HRKIT_ADMIN_PASSWORD": admin_password}, check=True,
                )
                result = subprocess.run(
                    [
                        postman, "collection", "run", str(COLLECTION),
                        "--env-var", f"baseUrl={base_url}",
                        "--env-var", f"adminEmail={ADMIN_EMAIL}",
                        "--env-var", f"adminPassword={admin_password}",
                        "--env-var", f"staffPassword={staff_password}",
                        "--no-report-events",
                        "--output", str(REPORTS),
                        *postman_args,
                    ],
                    cwd=ROOT,
                )
                return result.returncode
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--":
        args = args[1:]
    sys.exit(main(args))

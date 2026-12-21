"""Create the first admin account, so someone can sign in to a new installation.

Usage (from the project root):

    uv run python -m api.app.scripts.create_admin --email admin@example.com

The password is read from the HRKIT_ADMIN_PASSWORD environment variable, or asked for if that
is not set (it is never taken on the command line, where other users could see it). Running it
again for an existing admin changes nothing, so it is safe to use in deployment scripts.
"""

import argparse
import getpass
import os
import sys

from pydantic import ValidationError

import api.app.modules.models  # noqa: F401  (registers every table)
from api.app.core.database import SessionLocal, init_db
from api.app.core.exceptions import ConflictError
from api.app.core.security import Role
from api.app.modules.auth.schemas import UserCreate
from api.app.modules.auth.service import create_user, get_user_by_email

PASSWORD_ENV = "HRKIT_ADMIN_PASSWORD"


def _interactive() -> bool:
    """True only when a person can type at a real terminal."""
    if not sys.stdin.isatty():
        return False
    if os.name == "nt":
        # Windows reports the NUL device as a terminal too; only a real console has a console mode.
        import ctypes
        import msvcrt

        mode = ctypes.c_uint32()
        handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))
    return True


def _password() -> str:
    password = os.environ.get(PASSWORD_ENV)
    if password:
        return password
    if not _interactive():
        sys.exit(f"Set {PASSWORD_ENV}, or run this in a terminal to be asked for the password.")
    password = getpass.getpass("Password for the new admin: ")
    if password != getpass.getpass("Repeat the password: "):
        sys.exit("The passwords do not match.")
    return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create the first admin account.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Administrator", help="Full name (default: Administrator)")
    args = parser.parse_args(argv)

    init_db()  # a brand-new database may not have its tables yet
    with SessionLocal() as db:
        existing = get_user_by_email(db, args.email)
        if existing is not None:
            if existing.role == Role.ADMIN and existing.is_active:
                print(f"Admin {existing.email} already exists; nothing to do.")
                return 0
            sys.exit(f"{existing.email} already exists but is not an active admin; change it in the API instead.")

        try:
            data = UserCreate(email=args.email, full_name=args.name, role=Role.ADMIN, password=_password())
            user = create_user(db, data)
        except ValidationError as exc:
            sys.exit("Invalid details: " + "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in exc.errors()))
        except ConflictError as exc:  # created by someone else at the same moment
            sys.exit(exc.message)

    print(f"Created admin {user.email} (id {user.id}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

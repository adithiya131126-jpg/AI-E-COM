"""Create or reset an admin account in the configured app data store."""

from datetime import datetime, timezone
from getpass import getpass
from uuid import uuid4

from sqlalchemy.engine import make_url

from app.auth import EMAIL_PATTERN, password_hasher
from app.config import settings
from app.data_store import create_data_store


def reset_admin_account(store, email: str, password: str) -> str:
    normalized_email = email.strip().casefold()
    if not EMAIL_PATTERN.fullmatch(normalized_email) or len(normalized_email) > 320:
        raise ValueError("Enter a valid admin email address.")
    if not 12 <= len(password) <= 256:
        raise ValueError("Password must contain between 12 and 256 characters.")

    users = store.read_collection("users")
    user = next((row for row in users if row.get("email", "").casefold() == normalized_email), None)
    action = "reset" if user else "created"
    if user is None:
        user = {
            "id": f"user-{uuid4().hex}",
            "email": normalized_email,
            "name": "STREETLANE Admin",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        users.append(user)
    user["password_hash"] = password_hasher.hash(password)
    user["role"] = "admin"
    store.write_collection("users", users)
    return action


def describe_database() -> str:
    if settings.data_backend.lower() == "json":
        return f"JSON data store: {(settings.data_dir / 'users.json').resolve()}"
    if settings.data_backend.lower() == "postgres":
        url = make_url(settings.database_url)
        host = url.host or "local socket"
        port = f":{url.port}" if url.port else ""
        database = url.database or "unspecified database"
        return f"PostgreSQL database: {host}{port}/{database} (credentials hidden)"
    raise ValueError("DATA_BACKEND must be json or postgres.")


def main() -> int:
    try:
        print(f"Target: {describe_database()}")
        email = input("Admin email: ")
        password = getpass("New admin password (hidden): ")
        confirmation = getpass("Confirm new admin password (hidden): ")
        if password != confirmation:
            print("Passwords did not match. No changes were made.")
            return 1

        store = create_data_store()
        action = reset_admin_account(store, email, password)
        print(f"Admin account {action} successfully.")
        return 0
    except (ValueError, RuntimeError) as error:
        print(f"Admin reset failed: {error}")
        return 1
    except Exception:
        # Driver errors can contain connection strings; keep credentials out of output.
        print("Admin reset failed while accessing the configured database. Check backend configuration and database availability.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

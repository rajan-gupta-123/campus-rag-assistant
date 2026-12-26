import os
from datetime import datetime, timezone

from pydantic import ValidationError
from pymongo.errors import DuplicateKeyError

from backend.app.database import ensure_indexes, get_database
from backend.app.email_utils import normalize_email
from backend.app.security import hash_password


def seed_account(role: str):
    prefix = role.upper()
    email = os.getenv(f"SEED_{prefix}_EMAIL", "").strip()
    password = os.getenv(f"SEED_{prefix}_PASSWORD", "")
    name = os.getenv(f"SEED_{prefix}_NAME", role.title())
    if not email or not password:
        raise RuntimeError(f"SEED_{prefix}_EMAIL and SEED_{prefix}_PASSWORD are required")
    try:
        email = normalize_email(email)
    except ValidationError as error:
        raise RuntimeError(f"SEED_{prefix}_EMAIL must be a valid email address") from error
    if len(password) < 12:
        raise RuntimeError(f"SEED_{prefix}_PASSWORD must be at least 12 characters")
    try:
        get_database().users.insert_one(
            {
                "name": name,
                "email": email,
                "password_hash": hash_password(password),
                "role": role,
                "is_active": True,
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
                "last_login_at": None,
            }
        )
    except DuplicateKeyError:
        print(f"Account already exists: {email} (left unchanged)")
        return
    print(f"Created {role} account: {email}")


def main():
    ensure_indexes()
    seed_account("admin")
    seed_account("employee")


if __name__ == "__main__":
    main()

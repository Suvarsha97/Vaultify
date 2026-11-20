"""Password hashing. Passwords are never stored as plain text."""

import bcrypt


def hash_password(password: str) -> str:
    """Return a bcrypt hash (includes a random salt) safe to store in the database."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Check a login attempt against the stored hash."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
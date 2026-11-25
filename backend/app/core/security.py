"""Passwords and login tokens.

Passwords are stored only as bcrypt hashes. After a successful login the API hands out a
signed token (a JWT) that the browser sends with every request to prove who it is.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"

# Checked when an email is not found, so a wrong email takes as long as a wrong password.
# This stops attackers from discovering which emails have accounts by timing the reply.
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt()).decode("utf-8")


def hash_password(password: str) -> str:
    """Return a bcrypt hash (includes a random salt) safe to store in the database."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    """Check a login attempt against the stored hash (or a dummy hash if there is none)."""
    stored = (password_hash or _DUMMY_HASH).encode("utf-8")
    matches = bcrypt.checkpw(password.encode("utf-8"), stored)
    return matches and password_hash is not None


@dataclass(frozen=True)
class TokenData:
    kind: str  # "customer" or "agent"
    user_id: str  # customer_id as text, or agent_code
    role: str  # customer, agent, lead or admin
    name: str
    version: int = 0  # the account's session version: raising it signs out old tokens


def create_access_token(data: TokenData) -> tuple[str, int]:
    """Return a signed token and how many seconds it stays valid."""
    settings = get_settings()
    lifetime = timedelta(minutes=settings.jwt_expire_minutes)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": f"{data.kind}:{data.user_id}",
        "role": data.role,
        "name": data.name,
        "ver": data.version,
        "iat": now,
        "exp": now + lifetime,
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> TokenData | None:
    """Return the token's contents, or None if it is invalid, tampered with or expired."""
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=[JWT_ALGORITHM])
        kind, user_id = payload["sub"].split(":", 1)
        return TokenData(
            kind=kind,
            user_id=user_id,
            role=payload["role"],
            name=payload["name"],
            version=int(payload.get("ver", 0)),
        )
    except (jwt.PyJWTError, KeyError, ValueError):
        return None

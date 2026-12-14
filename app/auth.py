"""Authentication: password hashing and JWT bearer tokens.

Both pieces are implemented with the Python standard library only, so the
project has no fragile native dependencies:

* Passwords are hashed with PBKDF2-HMAC-SHA256 (``hashlib.pbkdf2_hmac``)
  using a fresh 16-byte random salt per password and, by default, 600,000
  iterations (the OWASP recommendation for PBKDF2-HMAC-SHA256). The stored
  format is ``pbkdf2_sha256$<iterations>$<salt_b64>$<hash_b64>`` so the
  parameters travel with the hash and can be raised later.
* Access tokens are HS256 JSON Web Tokens signed and verified with
  ``hmac``/``hashlib``/``base64``. The signing secret comes from the
  ``JWT_SECRET_KEY`` environment variable; the built-in default is for local
  development only and must be overridden in any real deployment.

Honest trade-off: a production service would normally use a well-reviewed
library (e.g. PyJWT / pwdlib with Argon2 or bcrypt) rather than hand-rolled
token code. The stdlib approach here keeps installs reliable while still
demonstrating the underlying mechanics correctly.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User

# --------------------------------------------------------------------------- #
# Password hashing (PBKDF2-HMAC-SHA256)
# --------------------------------------------------------------------------- #
_ALGORITHM = "pbkdf2_sha256"
_SALT_BYTES = 16


def _iterations() -> int:
    # Read at call time so tests can lower it via the environment.
    return int(os.getenv("PASSWORD_HASH_ITERATIONS", "600000"))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    iterations = _iterations()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "$".join(
        [
            _ALGORITHM,
            str(iterations),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        ]
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations_str, salt_b64, digest_b64 = stored_hash.split("$")
        if algorithm != _ALGORITHM:
            return False
        iterations = int(iterations_str)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


# --------------------------------------------------------------------------- #
# JWT (HS256) implemented with the standard library
# --------------------------------------------------------------------------- #
def _secret_key() -> bytes:
    # Development-only default; set JWT_SECRET_KEY in any real deployment.
    return os.getenv("JWT_SECRET_KEY", "dev-only-secret-change-me").encode("utf-8")


def _expire_minutes() -> int:
    return int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))  # 24 hours


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def _sign(signing_input: str) -> str:
    signature = hmac.new(
        _secret_key(), signing_input.encode("ascii"), hashlib.sha256
    ).digest()
    return _b64url_encode(signature)


def create_access_token(user_id: int) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + _expire_minutes() * 60,
    }
    signing_input = ".".join(
        [
            _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8")),
            _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")),
        ]
    )
    return f"{signing_input}.{_sign(signing_input)}"


def decode_access_token(token: str) -> dict | None:
    """Return the payload if the signature and expiry check out, else None."""
    try:
        header_segment, payload_segment, signature_segment = token.split(".")
    except ValueError:
        return None

    signing_input = f"{header_segment}.{payload_segment}"
    if not hmac.compare_digest(_sign(signing_input), signature_segment):
        return None

    try:
        header = json.loads(_b64url_decode(header_segment))
        payload = json.loads(_b64url_decode(payload_segment))
    except (ValueError, TypeError):
        return None

    if header.get("alg") != "HS256":
        return None
    if int(payload.get("exp", 0)) <= int(time.time()):
        return None
    return payload


# --------------------------------------------------------------------------- #
# FastAPI dependency: resolve the current user from the bearer token
# --------------------------------------------------------------------------- #
_bearer_scheme = HTTPBearer(auto_error=False)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise _UNAUTHORIZED
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise _UNAUTHORIZED
    try:
        user_id = int(payload.get("sub", ""))
    except (TypeError, ValueError):
        raise _UNAUTHORIZED from None
    user = db.get(User, user_id)
    if user is None:
        raise _UNAUTHORIZED
    return user

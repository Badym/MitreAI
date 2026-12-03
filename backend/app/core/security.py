from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi.concurrency import run_in_threadpool
from pwdlib import PasswordHash

JWT_ALGORITHM = "HS256"
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128

_password_hasher = PasswordHash.recommended()


async def hash_password(password: str) -> str:
    return await run_in_threadpool(_password_hasher.hash, password)


async def verify_password(password: str, password_hash: str) -> bool:
    return await run_in_threadpool(_password_hasher.verify, password, password_hash)


# Sprawdzany, gdy konto nie istnieje, żeby czas odpowiedzi nie zdradzał, czy e-mail jest w bazie.
DUMMY_PASSWORD_HASH = _password_hasher.hash("dummy-password")


@dataclass(frozen=True)
class TokenClaims:
    subject: str
    version: int


def create_access_token(claims: TokenClaims, secret: str, lifetime: timedelta) -> str:
    issued_at = datetime.now(UTC)
    payload = {
        "sub": claims.subject,
        "ver": claims.version,
        "iat": issued_at,
        "exp": issued_at + lifetime,
    }
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def read_token(token: str, secret: str) -> TokenClaims | None:
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
    except jwt.InvalidTokenError:
        return None

    version = payload.get("ver", 0)
    if not isinstance(version, int):
        return None
    return TokenClaims(subject=payload["sub"], version=version)

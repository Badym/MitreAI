from datetime import UTC, datetime, timedelta

import jwt

from app.core.security import (
    JWT_ALGORITHM,
    TokenClaims,
    create_access_token,
    hash_password,
    read_token,
    verify_password,
)

SECRET = "unit-test-secret-that-is-at-least-32-chars"
OTHER_SECRET = "other-secret-that-is-at-least-32-chars"
CLAIMS = TokenClaims(subject="user-1", version=3)


async def test_password_hash_matches_only_original_password() -> None:
    password_hash = await hash_password("tajne-haslo")

    assert password_hash != "tajne-haslo"
    assert await verify_password("tajne-haslo", password_hash)
    assert not await verify_password("inne-haslo", password_hash)


def test_token_contains_subject_and_version() -> None:
    token = create_access_token(CLAIMS, SECRET, timedelta(minutes=5))

    assert read_token(token, SECRET) == CLAIMS


def test_token_without_version_counts_as_version_zero() -> None:
    expires_at = datetime.now(UTC) + timedelta(minutes=5)
    token = jwt.encode({"sub": "user-1", "exp": expires_at}, SECRET, algorithm=JWT_ALGORITHM)

    assert read_token(token, SECRET) == TokenClaims(subject="user-1", version=0)


def test_expired_token_is_rejected() -> None:
    token = create_access_token(CLAIMS, SECRET, timedelta(seconds=-1))

    assert read_token(token, SECRET) is None


def test_token_signed_with_other_secret_is_rejected() -> None:
    token = create_access_token(CLAIMS, OTHER_SECRET, timedelta(minutes=5))

    assert read_token(token, SECRET) is None


def test_malformed_token_is_rejected() -> None:
    assert read_token("to-nie-jest-token", SECRET) is None

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.main import create_initial_admin
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository
from app.services import auth_service
from app.services.user_service import UserService
from tests.helpers import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    USER_PASSWORD,
    bearer,
    create_user,
    login,
)


async def test_admin_created_on_startup_can_log_in(client: AsyncClient) -> None:
    response = await login(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


async def test_admin_is_not_duplicated_on_restart(app: FastAPI) -> None:
    await create_initial_admin(get_settings())

    assert await User.find(User.role == UserRole.ADMIN).count() == 1


async def test_startup_does_not_crash_when_admin_email_belongs_to_regular_user(
    app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    await User.find(User.role == UserRole.ADMIN).delete()
    await UserService(UserRepository()).create_user(ADMIN_EMAIL, "haslo-zwyklego", "Zwykly")

    await create_initial_admin(get_settings())

    user = await User.find_one(User.email == ADMIN_EMAIL)
    assert user is not None
    assert user.role == UserRole.USER
    assert await User.find(User.role == UserRole.ADMIN).count() == 0
    assert "ma już konto" in caplog.text


async def test_startup_creates_admin_when_existing_admin_is_inactive(app: FastAPI) -> None:
    old_admin = await User.find_one(User.role == UserRole.ADMIN)
    assert old_admin is not None
    old_admin.is_active = False
    await old_admin.save()
    settings = get_settings().model_copy(update={"admin_email": "zapasowy@example.com"})

    await create_initial_admin(settings)

    new_admin = await User.find_one(User.email == "zapasowy@example.com")
    assert new_admin is not None
    assert new_admin.role == UserRole.ADMIN
    assert new_admin.is_active


async def test_login_rejects_too_long_password(client: AsyncClient) -> None:
    response = await login(client, ADMIN_EMAIL, "a" * 129)

    assert response.status_code == 401
    assert response.json() == {"detail": "Nieprawidłowy e-mail lub hasło"}


async def test_login_ignores_email_letter_case(client: AsyncClient) -> None:
    response = await login(client, "ADMIN@Example.com", ADMIN_PASSWORD)

    assert response.status_code == 200


async def test_login_with_wrong_password_returns_401(client: AsyncClient) -> None:
    response = await login(client, ADMIN_EMAIL, "zle-haslo")

    assert response.status_code == 401
    assert response.json() == {"detail": "Nieprawidłowy e-mail lub hasło"}
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_login_with_unknown_email_returns_same_error(client: AsyncClient) -> None:
    unknown = await login(client, "nikt@example.com", ADMIN_PASSWORD)
    wrong_password = await login(client, ADMIN_EMAIL, "zle-haslo")

    assert unknown.status_code == 401
    assert unknown.json() == wrong_password.json()


async def test_me_returns_current_user_without_password_hash(client: AsyncClient) -> None:
    token = (await login(client, ADMIN_EMAIL, ADMIN_PASSWORD)).json()["access_token"]

    response = await client.get("/api/auth/me", headers=bearer(token))

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == ADMIN_EMAIL
    assert body["role"] == "admin"
    assert body["last_login_at"] is not None
    assert "password_hash" not in body


async def test_me_requires_token(client: AsyncClient) -> None:
    response = await client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Wymagane logowanie"}


async def test_me_rejects_invalid_token(client: AsyncClient) -> None:
    response = await client.get("/api/auth/me", headers=bearer("to-nie-jest-token"))

    assert response.status_code == 401


async def test_deactivated_user_loses_access(client: AsyncClient) -> None:
    user_service = UserService(UserRepository())
    user = await user_service.create_user("jan@example.com", "haslo-jana", "Jan")
    token = (await login(client, "jan@example.com", "haslo-jana")).json()["access_token"]

    user.is_active = False
    await user.save()

    me = await client.get("/api/auth/me", headers=bearer(token))
    relogin = await login(client, "jan@example.com", "haslo-jana")
    assert me.status_code == 401
    assert relogin.status_code == 401
    assert relogin.json() == {"detail": "Konto jest nieaktywne"}


async def test_create_user_rejects_duplicate_email(app: FastAPI) -> None:
    user_service = UserService(UserRepository())
    await user_service.create_user("ola@example.com", "haslo-oli", "Ola")

    with pytest.raises(ConflictError):
        await user_service.create_user("OLA@example.com", "inne-haslo", "Ola 2")


async def test_password_reset_during_login_is_not_undone(
    client: AsyncClient, admin_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id = (await create_user(client, admin_headers, "jan@example.com")).json()["id"]
    check_password = auth_service.verify_password

    async def check_then_reset(password: str, password_hash: str) -> bool:
        matches = await check_password(password, password_hash)
        await client.patch(
            f"/api/users/{user_id}", json={"password": "nowe-haslo-jana"}, headers=admin_headers
        )
        return matches

    monkeypatch.setattr(auth_service, "verify_password", check_then_reset)
    racing_login = await login(client, "jan@example.com", USER_PASSWORD)
    monkeypatch.undo()

    token = racing_login.json()["access_token"]
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 401
    assert (await login(client, "jan@example.com", USER_PASSWORD)).status_code == 401
    assert (await login(client, "jan@example.com", "nowe-haslo-jana")).status_code == 200

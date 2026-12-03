import asyncio

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response

from app.core.config import get_settings
from app.models.user import User
from tests.helpers import bearer, login

PASSWORD = "haslo-rejestracji"


async def register(
    client: AsyncClient,
    email: str,
    password: str = PASSWORD,
    display_name: str = "Nowy",
    **extra: str,
) -> Response:
    payload = {"email": email, "password": password, "display_name": display_name, **extra}
    return await client.post("/api/auth/register", json=payload)


def disable_registration(app: FastAPI) -> None:
    settings = get_settings().model_copy(update={"registration_enabled": False})
    app.dependency_overrides[get_settings] = lambda: settings


async def test_register_creates_regular_account_and_logs_in(client: AsyncClient) -> None:
    response = await register(client, "Nowy@Example.com", display_name="  Nowy Użytkownik  ")

    assert response.status_code == 201
    me = await client.get("/api/auth/me", headers=bearer(response.json()["access_token"]))
    body = me.json()
    assert body["email"] == "nowy@example.com"
    assert body["display_name"] == "Nowy Użytkownik"
    assert body["role"] == "user"
    assert body["last_login_at"] is not None


async def test_registered_user_can_log_in_later(client: AsyncClient) -> None:
    await register(client, "nowy@example.com")

    assert (await login(client, "nowy@example.com", PASSWORD)).status_code == 200
    assert (await login(client, "nowy@example.com", "zle-haslo")).status_code == 401


async def test_duplicate_email_returns_409(client: AsyncClient) -> None:
    await register(client, "jan@example.com")

    response = await register(client, "JAN@example.com")

    assert response.status_code == 409
    assert response.json() == {"detail": "Użytkownik o tym adresie e-mail już istnieje"}


async def test_simultaneous_registrations_create_one_account(client: AsyncClient) -> None:
    responses = await asyncio.gather(
        register(client, "jan@example.com"),
        register(client, "jan@example.com"),
    )

    assert sorted(response.status_code for response in responses) == [201, 409]
    assert await User.find(User.email == "jan@example.com").count() == 1


async def test_cannot_register_as_admin(client: AsyncClient) -> None:
    response = await register(client, "sprytny@example.com", role="admin")

    assert response.status_code == 422
    assert await User.find(User.email == "sprytny@example.com").count() == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("password", "krotkie"),
        ("email", "to-nie-jest-email"),
        ("display_name", "   "),
    ],
)
async def test_invalid_registration_data_returns_422(
    client: AsyncClient, field: str, value: str
) -> None:
    payload = {"email": "nowy@example.com", "password": PASSWORD, "display_name": "Nowy"}
    payload[field] = value

    response = await client.post("/api/auth/register", json=payload)

    assert response.status_code == 422


async def test_options_report_that_registration_is_enabled(client: AsyncClient) -> None:
    response = await client.get("/api/auth/options")

    assert response.status_code == 200
    assert response.json() == {"registration_enabled": True}


async def test_disabled_registration_returns_403(app: FastAPI, client: AsyncClient) -> None:
    disable_registration(app)

    response = await register(client, "nowy@example.com")
    options = await client.get("/api/auth/options")

    assert response.status_code == 403
    assert response.json() == {
        "detail": "Rejestracja jest wyłączona. Konto może założyć administrator."
    }
    assert options.json() == {"registration_enabled": False}
    assert await User.find(User.email == "nowy@example.com").count() == 0

from fastapi import FastAPI
from httpx import AsyncClient

from app.core.exceptions import InvalidRequestError, ModelUnavailableError
from app.models.message import Message
from tests.fakes import FakeLLMProvider, fake_reply
from tests.helpers import new_conversation_id, override_settings, send_message


async def message_count(client: AsyncClient, headers: dict[str, str], conversation_id: str) -> int:
    response = await client.get(f"/api/conversations/{conversation_id}/messages", headers=headers)
    return len(response.json())


async def test_model_error_returns_502_and_saves_nothing(
    client: AsyncClient, user_headers: dict[str, str], llm_provider: FakeLLMProvider
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)
    llm_provider.error = ModelUnavailableError("Serwer modelu jest wyłączony")

    response = await send_message(client, user_headers, conversation_id, content="Opis PLC")

    assert response.status_code == 502
    assert response.json() == {"detail": "Serwer modelu jest wyłączony"}
    assert await message_count(client, user_headers, conversation_id) == 0
    conversation = await client.get(f"/api/conversations/{conversation_id}", headers=user_headers)
    assert conversation.json()["title"] == ""


async def test_unexpected_provider_error_is_reported_as_502(
    client: AsyncClient, user_headers: dict[str, str], llm_provider: FakeLLMProvider
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)
    llm_provider.error = RuntimeError("błąd w kodzie dostawcy")

    response = await send_message(client, user_headers, conversation_id, content="Opis PLC")

    assert response.status_code == 502
    assert response.json() == {"detail": "Model nie odpowiada. Spróbuj ponownie za chwilę."}
    assert await Message.find_all().count() == 0


async def test_message_can_be_sent_again_after_failure(
    client: AsyncClient, user_headers: dict[str, str], llm_provider: FakeLLMProvider
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)
    llm_provider.error = ModelUnavailableError("Chwilowa awaria")
    await send_message(client, user_headers, conversation_id, content="Opis PLC")

    llm_provider.error = None
    response = await send_message(client, user_headers, conversation_id, content="Opis PLC")

    assert response.status_code == 201
    messages = await client.get(
        f"/api/conversations/{conversation_id}/messages", headers=user_headers
    )
    assert [(item["role"], item["content"]) for item in messages.json()] == [
        ("user", "Opis PLC"),
        ("assistant", fake_reply("mock-small")),
    ]


async def test_model_gets_only_recent_history(
    app: FastAPI,
    client: AsyncClient,
    user_headers: dict[str, str],
    llm_provider: FakeLLMProvider,
) -> None:
    override_settings(app, llm_history_limit=3)
    conversation_id = await new_conversation_id(client, user_headers)
    for number in (1, 2, 3):
        await send_message(client, user_headers, conversation_id, content=f"Pytanie {number}")

    await send_message(client, user_headers, conversation_id, content="Pytanie 4")

    _, history = llm_provider.calls[-1]
    assert history == [
        ("user", "Pytanie 3"),
        ("assistant", fake_reply("mock-small")),
        ("user", "Pytanie 4"),
    ]


async def test_history_limit_of_one_sends_only_the_prompt(
    app: FastAPI,
    client: AsyncClient,
    user_headers: dict[str, str],
    llm_provider: FakeLLMProvider,
) -> None:
    override_settings(app, llm_history_limit=1)
    conversation_id = await new_conversation_id(client, user_headers)
    await send_message(client, user_headers, conversation_id, content="Pytanie 1")

    await send_message(client, user_headers, conversation_id, content="Pytanie 2")

    _, history = llm_provider.calls[-1]
    assert history == [("user", "Pytanie 2")]


async def test_domain_error_from_provider_keeps_its_status(
    client: AsyncClient, user_headers: dict[str, str], llm_provider: FakeLLMProvider
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)
    llm_provider.error = InvalidRequestError("Opis jest za długi dla modelu")

    response = await send_message(client, user_headers, conversation_id, content="Opis PLC")

    assert response.status_code == 422
    assert response.json() == {"detail": "Opis jest za długi dla modelu"}
    assert await message_count(client, user_headers, conversation_id) == 0

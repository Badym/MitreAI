import pytest
from httpx import AsyncClient

from app.llm.provider import ModelReply
from app.models.conversation import Conversation
from app.models.message import Message
from app.services.conversation_service import title_from_prompt
from tests.fakes import FakeLLMProvider, fake_reply
from tests.helpers import new_conversation_id
from tests.helpers import send_message as send

PROMPT = "Sterownik PLC S7-1200 z dostępem przez VPN"


async def test_send_message_returns_model_reply(
    client: AsyncClient, user_headers: dict[str, str]
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)

    response = await send(client, user_headers, conversation_id, content=PROMPT)

    assert response.status_code == 201
    body = response.json()
    assert body["user_message"]["role"] == "user"
    assert body["user_message"]["content"] == PROMPT
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["content"] == fake_reply("mock-small")
    assert body["assistant_message"]["model"] == "mock-small"
    assert body["conversation"]["title"] == PROMPT


async def test_model_receives_whole_conversation_history(
    client: AsyncClient, user_headers: dict[str, str], llm_provider: FakeLLMProvider
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)
    await send(client, user_headers, conversation_id, content="Pierwsze pytanie")

    await send(client, user_headers, conversation_id, content="Drugie pytanie")

    model, history = llm_provider.calls[-1]
    assert model == "mock-small"
    assert history == [
        ("user", "Pierwsze pytanie"),
        ("assistant", fake_reply("mock-small")),
        ("user", "Drugie pytanie"),
    ]


async def test_long_prompt_gives_shortened_title(
    client: AsyncClient, user_headers: dict[str, str]
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)

    response = await send(client, user_headers, conversation_id, content="a" * 100)

    title = response.json()["conversation"]["title"]
    assert len(title) == 60
    assert title.endswith("…")


async def test_selected_model_answers_and_becomes_conversation_model(
    client: AsyncClient, user_headers: dict[str, str]
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)

    response = await send(client, user_headers, conversation_id, content=PROMPT, model="mock-large")

    body = response.json()
    assert body["assistant_message"]["content"] == fake_reply("mock-large")
    assert body["conversation"]["model"] == "mock-large"


async def test_unknown_model_returns_422(client: AsyncClient, user_headers: dict[str, str]) -> None:
    conversation_id = await new_conversation_id(client, user_headers)

    response = await send(client, user_headers, conversation_id, content=PROMPT, model="gpt-x")

    assert response.status_code == 422


async def test_blank_prompt_returns_422(client: AsyncClient, user_headers: dict[str, str]) -> None:
    conversation_id = await new_conversation_id(client, user_headers)

    response = await send(client, user_headers, conversation_id, content="   ")

    assert response.status_code == 422


async def test_prompt_without_visible_text_returns_422(
    client: AsyncClient, user_headers: dict[str, str], llm_provider: FakeLLMProvider
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)

    response = await send(client, user_headers, conversation_id, content="\x1c\x1d")

    assert response.status_code == 422
    assert llm_provider.calls == []
    assert await Message.find_all().count() == 0


def test_title_from_prompt_without_visible_text_is_empty() -> None:
    assert title_from_prompt("\x1c\x1d") == ""
    assert title_from_prompt("\n  Sterownik PLC  \ndrugi wiersz") == "Sterownik PLC"


async def test_messages_are_listed_in_order(
    client: AsyncClient, user_headers: dict[str, str]
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)
    await send(client, user_headers, conversation_id, content="Pierwsze pytanie")
    await send(client, user_headers, conversation_id, content="Drugie pytanie")

    response = await client.get(
        f"/api/conversations/{conversation_id}/messages", headers=user_headers
    )

    messages = [(item["role"], item["content"]) for item in response.json()]
    assert messages == [
        ("user", "Pierwsze pytanie"),
        ("assistant", fake_reply("mock-small")),
        ("user", "Drugie pytanie"),
        ("assistant", fake_reply("mock-small")),
    ]


async def test_new_message_moves_conversation_to_top(
    client: AsyncClient, user_headers: dict[str, str]
) -> None:
    older_id = await new_conversation_id(client, user_headers)
    await new_conversation_id(client, user_headers)

    await send(client, user_headers, older_id, content=PROMPT)
    response = await client.get("/api/conversations", headers=user_headers)

    assert response.json()[0]["id"] == older_id


async def test_cannot_use_other_users_conversation(
    client: AsyncClient,
    user_headers: dict[str, str],
    other_user_headers: dict[str, str],
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)

    sent = await send(client, other_user_headers, conversation_id, content=PROMPT)
    listed = await client.get(
        f"/api/conversations/{conversation_id}/messages", headers=other_user_headers
    )

    assert sent.status_code == 404
    assert listed.status_code == 404


async def test_models_endpoint_lists_models_with_default(
    client: AsyncClient, user_headers: dict[str, str]
) -> None:
    response = await client.get("/api/models", headers=user_headers)
    anonymous = await client.get("/api/models")

    assert response.json() == [
        {"id": "mock-small", "is_default": True},
        {"id": "mock-large", "is_default": False},
    ]
    assert anonymous.status_code == 401


async def test_conversation_deleted_while_model_answers_stays_deleted(
    client: AsyncClient,
    user_headers: dict[str, str],
    llm_provider: FakeLLMProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)
    answer = llm_provider.generate

    async def delete_then_answer(model: str, history: list[Message]) -> ModelReply:
        await client.delete(f"/api/conversations/{conversation_id}", headers=user_headers)
        return await answer(model, history)

    monkeypatch.setattr(llm_provider, "generate", delete_then_answer)

    response = await send(client, user_headers, conversation_id, content=PROMPT)

    assert response.status_code == 404
    assert await Conversation.find_all().count() == 0
    assert await Message.find_all().count() == 0


async def test_rename_while_model_answers_is_kept(
    client: AsyncClient,
    user_headers: dict[str, str],
    llm_provider: FakeLLMProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conversation_id = await new_conversation_id(client, user_headers)
    answer = llm_provider.generate

    async def rename_then_answer(model: str, history: list[Message]) -> ModelReply:
        await client.patch(
            f"/api/conversations/{conversation_id}",
            json={"title": "Moja nazwa", "is_archived": True},
            headers=user_headers,
        )
        return await answer(model, history)

    monkeypatch.setattr(llm_provider, "generate", rename_then_answer)

    response = await send(client, user_headers, conversation_id, content=PROMPT)

    assert response.status_code == 201
    conversation = response.json()["conversation"]
    assert conversation["title"] == "Moja nazwa"
    assert conversation["is_archived"] is True

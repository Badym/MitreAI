import json

import httpx

from app.llm.rag_provider import UNAVAILABLE, RagProvider, reply_text
from app.models.message import Message, MessageRole

ANALYSIS = {
    "input_type": "auto",
    "attack_version": "20.1",
    "assets": [],
    "llm": {
        "status": "ok",
        "model": "gemini-test",
        "summary": "Wygląda na manipulację widokiem operatora.",
        "message": None,
        "tokens_in": 3000,
        "tokens_out": 200,
    },
    "techniques": [
        {"id": "T0832", "name": "Manipulation of View", "reason": "HMI pokazywało normę."},
    ],
    "candidates": [],
}


def history(*texts: tuple[MessageRole, str]) -> list[Message]:
    # Message to dokument Beanie; do testu wystarczy model_construct bez bazy.
    return [Message.model_construct(role=role, content=text) for role, text in texts]


def provider(handler) -> tuple[RagProvider, list[dict]]:
    requests: list[dict] = []

    def record(request: httpx.Request) -> httpx.Response:
        requests.append({"url": str(request.url), "json": json.loads(request.content)})
        return handler(request)

    return RagProvider("http://rag:8000/", 5, transport=httpx.MockTransport(record)), requests


async def test_sends_last_user_message_and_returns_analysis() -> None:
    rag, requests = provider(lambda _: httpx.Response(200, json=ANALYSIS))
    reply = await rag.generate(
        "attack-gemini",
        history(
            (MessageRole.USER, "pierwszy opis"),
            (MessageRole.ASSISTANT, "odpowiedź"),
            (MessageRole.USER, "HMI pokazywało normę, a zawór się otworzył"),
        ),
    )

    assert requests == [
        {
            "url": "http://rag:8000/api/analyze",
            "json": {
                "text": "HMI pokazywało normę, a zawór się otworzył",
                "input_type": "auto",
                "use_llm": True,
                "history": [
                    {"role": "user", "content": "pierwszy opis"},
                    {"role": "assistant", "content": "odpowiedź"},
                ],
            },
        }
    ]
    assert reply.analysis == ANALYSIS
    assert (reply.tokens_in, reply.tokens_out) == (3000, 200)
    assert "T0832 Manipulation of View: HMI pokazywało normę." in reply.content
    assert reply.content.startswith("Wygląda na manipulację")


async def test_search_only_model_disables_llm() -> None:
    rag, requests = provider(lambda _: httpx.Response(200, json=ANALYSIS))
    await rag.generate(
        "attack-search",
        history((MessageRole.USER, "pierwszy"), (MessageRole.USER, "opis")),
    )
    assert requests[0]["json"]["use_llm"] is False
    assert "history" not in requests[0]["json"]


async def test_unavailable_replies_are_filtered_from_history() -> None:
    rag, requests = provider(lambda _: httpx.Response(200, json=ANALYSIS))
    await rag.generate(
        "attack-gemini",
        history(
            (MessageRole.USER, "opis 1"),
            (MessageRole.ASSISTANT, UNAVAILABLE),
            (MessageRole.USER, "opis 2"),
        ),
    )
    assert requests[0]["json"]["history"] == [{"role": "user", "content": "opis 1"}]


async def test_unavailable_service_gives_a_reply_instead_of_an_error() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    for handler in (refuse, lambda _: httpx.Response(503)):
        rag, _ = provider(handler)
        reply = await rag.generate("attack-gemini", history((MessageRole.USER, "opis")))
        assert reply.content == UNAVAILABLE
        assert reply.analysis is None


def test_reply_text_without_techniques_and_with_fallback_message() -> None:
    text = reply_text(
        {
            "llm": {"summary": None, "message": "Model chwilowo nie odpowiada."},
            "techniques": [],
        }
    )
    assert text.splitlines() == [
        "Model chwilowo nie odpowiada.",
        "Nie znaleziono technik MITRE ATT&CK for ICS pasujących do opisu.",
    ]


def test_reply_text_starts_with_interpretation_when_present() -> None:
    text = reply_text({**ANALYSIS, "query": {"interpretation": "Atak na sterownik."}})
    assert text.splitlines()[0] == "Jak zrozumiano opis: Atak na sterownik."


def test_reply_text_uses_english_labels_for_english_analysis() -> None:
    text = reply_text(
        {
            **ANALYSIS,
            "language": "en",
            "query": {"interpretation": "Attack on HMI."},
            "llm": {**ANALYSIS["llm"], "summary": "Remote HMI manipulation."},
            "techniques": [
                {"id": "T0831", "name": "Manipulation of Control", "reason": "Raised dosing."}
            ],
        }
    )
    assert text.splitlines() == [
        "How the description was understood: Attack on HMI.",
        "Remote HMI manipulation.",
        "Matching MITRE ATT&CK for ICS techniques:",
        "- T0831 Manipulation of Control: Raised dosing.",
    ]

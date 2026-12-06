"""Dostawca odpowiedzi oparty na serwisie RAG (katalog rag/, endpoint POST /api/analyze).

Serwis RAG wyszukuje techniki MITRE ATT&CK for ICS pasujące do opisu, a model językowy
(Gemini) wybiera z nich pasujące i je uzasadnia. Tu tylko:
- wysyłamy ostatnią wiadomość użytkownika oraz (w trybie LLM) do 6 wcześniejszych wiadomości
  rozmowy jako kontekst (z pominięciem komunikatów o niedostępności),
- wybieramy tryb na podstawie modelu z czatu: SEARCH_ONLY_MODEL = samo wyszukiwanie bez historii,
  każdy inny = wyszukiwanie + LLM,
- z wyniku robimy tekst odpowiedzi (content) i zapisujemy cały wynik w `analysis`,
  z którego frontend rysuje karty technik.

Gdy serwis RAG nie odpowiada, czat dostaje odpowiedź z informacją o błędzie, a nie wyjątek,
więc wiadomość użytkownika nie zostaje bez odpowiedzi.
"""

import logging
from typing import Any

import httpx

from app.llm.provider import ModelReply
from app.models.message import Message, MessageRole

logger = logging.getLogger(__name__)

SEARCH_ONLY_MODEL = "attack-search"
MAX_HISTORY_MESSAGES = 6
UNAVAILABLE = (
    "Serwis analizy MITRE ATT&CK jest chwilowo niedostępny (np. jeszcze się uruchamia). "
    "Spróbuj ponownie za chwilę."
)


class RagProvider:
    def __init__(
        self, base_url: str, timeout_s: float, transport: httpx.AsyncBaseTransport | None = None
    ):
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_s
        self._transport = transport  # w testach: httpx.MockTransport

    async def generate(self, model: str, history: list[Message]) -> ModelReply:
        last_user_index = next(
            (i for i in range(len(history) - 1, -1, -1) if history[i].role == MessageRole.USER),
            None,
        )
        text = history[last_user_index].content if last_user_index is not None else ""
        use_llm = model != SEARCH_ONLY_MODEL
        payload: dict[str, Any] = {"text": text, "input_type": "auto", "use_llm": use_llm}
        if use_llm and last_user_index:
            prior = [
                {"role": m.role.value, "content": m.content}
                for m in history[:last_user_index]
                if m.content.strip() and m.content != UNAVAILABLE
            ][-MAX_HISTORY_MESSAGES:]
            if prior:
                payload["history"] = prior
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(f"{self._base_url}/api/analyze", json=payload)
                response.raise_for_status()
                analysis: dict[str, Any] = response.json()
        except (httpx.HTTPError, ValueError) as error:
            logger.warning("Serwis RAG niedostępny: %r", error)
            return ModelReply(content=UNAVAILABLE)

        llm = analysis.get("llm", {})
        return ModelReply(
            content=reply_text(analysis),
            tokens_in=llm.get("tokens_in"),
            tokens_out=llm.get("tokens_out"),
            analysis=analysis,
        )


def reply_text(analysis: dict[str, Any]) -> str:
    """Odpowiedź jako zwykły tekst: zapis w historii i podgląd tam, gdzie nie ma kart."""
    is_english = bool(analysis.get("language")) and analysis.get("language") != "pl"
    llm = analysis.get("llm", {})
    techniques = analysis.get("techniques", [])
    lines = []
    query = analysis.get("query") or {}
    if query.get("interpretation"):
        prefix = "How the description was understood" if is_english else "Jak zrozumiano opis"
        lines.append(f"{prefix}: {query['interpretation']}")
    if llm.get("summary"):
        lines.append(llm["summary"])
    if llm.get("message"):
        lines.append(llm["message"])
    if not techniques:
        lines.append(
            "No matching MITRE ATT&CK for ICS techniques found."
            if is_english
            else "Nie znaleziono technik MITRE ATT&CK for ICS pasujących do opisu."
        )
    else:
        lines.append(
            "Matching MITRE ATT&CK for ICS techniques:"
            if is_english
            else "Pasujące techniki MITRE ATT&CK for ICS:"
        )
        for technique in techniques:
            line = f"- {technique['id']} {technique['name']}"
            if technique.get("reason"):
                line += f": {technique['reason']}"
            lines.append(line)
    return "\n".join(lines)

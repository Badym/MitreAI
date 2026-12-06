"""Klient Gemini API (Google AI Studio).

Uruchomiony bezpośrednio wypisuje modele dostępne dla klucza z RAG_GEMINI_API_KEY:
    uv run python -m app.llm.gemini
"""

import json
import logging
import time
from dataclasses import replace

from google import genai
from google.genai import errors, types

from app.core.config import get_settings
from app.llm.base import Candidate, HistoryTurn, LLMError, LLMResult, QueryExpansion, Selection
from app.llm.prompt import (
    EXPAND_INSTRUCTION,
    MAX_ASSETS,
    MAX_QUERIES,
    SYSTEM_INSTRUCTION,
    build_expand_prompt,
    build_prompt,
    expand_schema,
    response_schema,
)

logger = logging.getLogger(__name__)

# 429 = limit zapytań, 5xx = przeciążenie po stronie Google; warto spróbować jeszcze raz.
RETRYABLE_CODES = {429, 500, 502, 503, 504}


def create_client(api_key: str, timeout_s: float) -> genai.Client:
    return genai.Client(api_key=api_key, http_options={"timeout": int(timeout_s * 1000)})


def list_text_models(client: genai.Client) -> list[str]:
    return sorted(
        model.name.removeprefix("models/")
        for model in client.models.list()
        if "generateContent" in (model.supported_actions or [])
    )


def _normalize_language(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip().lower()
    if not normalized:
        return None
    if normalized.startswith(("pl", "pol")):
        return "pl"
    return "en"


class GeminiClient:
    def __init__(self, client: genai.Client, model: str, retries: int = 2) -> None:
        self._client = client
        self._model = model
        self._retries = retries

    @property
    def model(self) -> str:
        return self._model

    def expand(
        self,
        text: str,
        asset_names: list[str],
        history: list[HistoryTurn] | None = None,
    ) -> QueryExpansion:
        config = types.GenerateContentConfig(
            system_instruction=EXPAND_INSTRUCTION,
            response_mime_type="application/json",
            response_json_schema=expand_schema(asset_names),
            temperature=0,
        )
        response = self._generate(build_expand_prompt(text, asset_names, history), config)
        try:
            data = json.loads(response.text or "")
            allowed = set(asset_names)
            assets = list(dict.fromkeys(a for a in data["assets"] if a in allowed))[:MAX_ASSETS]
            queries = [q.strip() for q in data["queries"] if q.strip()][:MAX_QUERIES]
            expansion = QueryExpansion(
                interpretation=data["interpretation"].strip(),
                input_type=data["input_type"],
                assets=assets,
                queries=queries,
                language=_normalize_language(data.get("language")),
            )
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise LLMError(f"Gemini zwrócił odpowiedź w złym formacie: {error}") from error
        if expansion.input_type not in ("component", "threat", "incident"):
            raise LLMError(f"Nieznany rodzaj opisu od Gemini: {expansion.input_type}")

        usage = response.usage_metadata
        return replace(
            expansion,
            tokens_in=usage.prompt_token_count if usage else None,
            tokens_out=usage.candidates_token_count if usage else None,
        )

    def select(
        self,
        text: str,
        input_type: str,
        candidates: list[Candidate],
        history: list[HistoryTurn] | None = None,
    ) -> LLMResult:
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            response_json_schema=response_schema(candidates),
            temperature=0,  # ta sama odpowiedź na to samo pytanie, na ile model pozwala
        )
        prompt = build_prompt(text, input_type, candidates, history)
        response = self._generate(prompt, config)
        try:
            data = json.loads(response.text or "")
            selections = [
                Selection(id=item["id"], reason=item["reason"]) for item in data["selected"]
            ]
            summary = data["summary"]
        except (ValueError, KeyError, TypeError) as error:
            raise LLMError(f"Gemini zwrócił odpowiedź w złym formacie: {error}") from error

        usage = response.usage_metadata
        return LLMResult(
            selections=selections,
            summary=summary,
            model=self._model,
            language=_normalize_language(data.get("language")),
            tokens_in=usage.prompt_token_count if usage else None,
            tokens_out=usage.candidates_token_count if usage else None,
        )

    def _generate(self, prompt: str, config: types.GenerateContentConfig):
        for attempt in range(self._retries + 1):
            try:
                return self._client.models.generate_content(
                    model=self._model, contents=prompt, config=config
                )
            except errors.APIError as error:
                retry = error.code in RETRYABLE_CODES and attempt < self._retries
                logger.warning("Gemini %s: %s %s", self._model, error.code, error.message)
                if not retry:
                    raise LLMError(f"Gemini niedostępny ({error.code})") from error
                time.sleep(2 * (attempt + 1))
            except Exception as error:  # sieć, timeout
                raise LLMError(f"Brak połączenia z Gemini: {error}") from error
        raise LLMError("Gemini niedostępny")


if __name__ == "__main__":
    settings = get_settings()
    if settings.gemini_api_key is None:
        raise SystemExit("Brak RAG_GEMINI_API_KEY w rag/.env")
    client = create_client(settings.gemini_api_key.get_secret_value(), settings.gemini_timeout_s)
    for name in list_text_models(client):
        marker = "  <- ustawiony (RAG_GEMINI_MODEL)" if name == settings.gemini_model else ""
        print(name + marker)

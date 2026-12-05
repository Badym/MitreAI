import hashlib
import re

import numpy as np

from app.llm.base import Candidate, HistoryTurn, LLMError, LLMResult, QueryExpansion, Selection

# Wzbogacenie, które niczego nie dodaje: wyszukiwanie jak bez kroku 1.
NO_EXPANSION = QueryExpansion(interpretation="Opis.", input_type="threat", assets=[], queries=[])


class FakeLLM:
    """Zamiennik Gemini: zwraca podany wybór i zapamiętuje, z czym go wywołano."""

    def __init__(
        self,
        selections: list[Selection] | None = None,
        fail: bool = False,
        expansion: QueryExpansion = NO_EXPANSION,
        fail_expand: bool = False,
    ) -> None:
        self.selections = selections or []
        self.fail = fail
        self.expansion = expansion
        self.fail_expand = fail_expand
        self.calls: list[tuple[str, str, list[Candidate]]] = []
        self.expand_calls: list[tuple[str, list[str]]] = []
        self.history_calls: list[list[HistoryTurn] | None] = []

    def expand(
        self,
        text: str,
        asset_names: list[str],
        history: list[HistoryTurn] | None = None,
    ) -> QueryExpansion:
        self.expand_calls.append((text, asset_names))
        self.history_calls.append(history)
        if self.fail or self.fail_expand:
            raise LLMError("symulowana awaria")
        return self.expansion

    @property
    def model(self) -> str:
        return "fake-llm"

    def select(
        self,
        text: str,
        input_type: str,
        candidates: list[Candidate],
        history: list[HistoryTurn] | None = None,
    ) -> LLMResult:
        self.calls.append((text, input_type, candidates))
        self.history_calls.append(history)
        if self.fail:
            raise LLMError("symulowana awaria")
        return LLMResult(
            selections=self.selections, summary="Ocena testowa.", model=self.model, tokens_in=10
        )


WORD = re.compile(r"\w+")


class HashingEmbedder:
    """Szybki zamiennik modelu do testów: wektor = policzone słowa (bag of words).

    Teksty z tymi samymi słowami są podobne, z różnymi - nie. Nie rozumie znaczenia ani
    języków, ale wystarcza, żeby sprawdzić logikę wyszukiwania bez modelu ważącego 2 GB.
    """

    def __init__(self, dimension: int = 512) -> None:
        self.dimension = dimension
        self.documents_encoded = 0

    @property
    def fingerprint(self) -> str:
        return f"hashing-{self.dimension}"

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        self.documents_encoded += len(texts)
        return np.stack([self._vector(text) for text in texts])

    def encode_query(self, text: str) -> np.ndarray:
        return self._vector(text)

    def _vector(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dimension, dtype=np.float32)
        for word in WORD.findall(text.lower()):
            bucket = int.from_bytes(hashlib.md5(word.encode()).digest()[:4], "little")
            vector[bucket % self.dimension] += 1.0
        norm = np.linalg.norm(vector)
        return vector / norm if norm else vector

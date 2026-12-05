"""Krok 2 wyszukiwania: zamiana tekstu na wektor (embedding).

Model embeddingów czyta tekst i zwraca wektor liczb (dla bge-m3: 1024 liczby). Model był
trenowany tak, żeby teksty o podobnym znaczeniu dawały wektory skierowane w podobną stronę -
niezależnie od użytych słów, a dla modeli wielojęzycznych także niezależnie od języka.
"Sterownik wgrał zmieniony program" i "Program Download" mają różne słowa, ale bliskie wektory.

Wektory są normalizowane (długość 1), więc podobieństwo dwóch tekstów to iloczyn skalarny
wektorów, czyli cosinus kąta między nimi: 1 = to samo znaczenie, około 0 = nic wspólnego.

Reszta serwisu zna tylko interfejs Embedder. Dzięki temu:
- testy używają szybkiego HashingEmbedder (tests/) zamiast modelu ważącego ponad 2 GB,
- inny model (np. embedder NVIDIA albo Gemini) to nowa klasa z tymi samymi metodami.
"""

import logging
from typing import Protocol

import numpy as np

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    @property
    def fingerprint(self) -> str:
        """Jednoznaczny opis modelu i ustawień; zmiana unieważnia zapisany indeks."""
        ...

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        """Wektory dokumentów: macierz (liczba tekstów x wymiar), wiersze o długości 1."""
        ...

    def encode_query(self, text: str) -> np.ndarray:
        """Wektor pytania użytkownika (wymiar), o długości 1."""
        ...


class SentenceTransformerEmbedder:
    """Model z Hugging Face uruchamiany przez bibliotekę sentence-transformers.

    bge-m3 nie wymaga prefiksów; modele E5 wymagają "query: " i "passage: ",
    dlatego prefiksy są parametrami.
    """

    def __init__(
        self,
        model_name: str,
        revision: str | None,
        device: str,
        max_seq_length: int,
        query_prefix: str = "",
        document_prefix: str = "",
    ) -> None:
        from sentence_transformers import SentenceTransformer  # import ciężki, ładowany leniwie

        if device == "auto":
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info("Wczytywanie modelu %s (%s) na %s", model_name, revision or "latest", device)
        self._model = SentenceTransformer(model_name, revision=revision, device=device)
        # Dłuższe teksty są obcinane. 512 tokenów to około 350-400 słów; tak było w badaniach.
        self._model.max_seq_length = max_seq_length
        self._query_prefix = query_prefix
        self._document_prefix = document_prefix
        self._fingerprint = (
            f"{model_name}@{revision or 'latest'}|max_seq_length={max_seq_length}"
            f"|q={query_prefix!r}|d={document_prefix!r}"
        )

    @property
    def fingerprint(self) -> str:
        return self._fingerprint

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        return self._encode([self._document_prefix + text for text in texts], batch_size=8)

    def encode_query(self, text: str) -> np.ndarray:
        return self._encode([self._query_prefix + text], batch_size=1)[0]

    def _encode(self, texts: list[str], batch_size: int) -> np.ndarray:
        vectors = self._model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return vectors.astype(np.float32)

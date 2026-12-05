"""Krok 3 wyszukiwania: indeks wektorów i szukanie najbliższych.

Indeks to macierz: jeden wiersz = wektor jednego dokumentu (104 techniki albo 18 assetów).
Szukanie to mnożenie tej macierzy przez wektor pytania - wychodzi podobieństwo pytania do
każdego dokumentu - i posortowanie wyników. Przy ~120 dokumentach to mikrosekundy, więc baza
wektorowa (Qdrant, Chroma...) nie jest potrzebna; ma sens dopiero przy milionach wektorów.

Liczenie wektorów dokumentów zajmuje od kilku sekund (GPU) do kilku minut (CPU), więc wynik
zapisujemy w pliku .npz. Nazwa pliku zawiera skrót z modelu i treści wszystkich dokumentów:
gdy zmieni się wersja ATT&CK, model albo sposób budowania tekstu, skrót jest inny i indeks
liczy się od nowa. Nie da się więc przypadkiem szukać starym indeksem.
"""

import hashlib
import logging
import time
from pathlib import Path

import numpy as np

from app.search.documents import SearchDocument
from app.search.embedder import Embedder

logger = logging.getLogger(__name__)


class VectorIndex:
    def __init__(self, ids: list[str], vectors: np.ndarray) -> None:
        if len(ids) != len(vectors):
            raise ValueError("Liczba ID i wektorów musi być taka sama")
        self.ids = ids
        self.vectors = vectors
        self._position = {doc_id: position for position, doc_id in enumerate(ids)}

    def __len__(self) -> int:
        return len(self.ids)

    def scores(self, query: np.ndarray) -> dict[str, float]:
        """Podobieństwo pytania do każdego dokumentu (cosinus, bo wektory mają długość 1)."""
        similarities = self.vectors @ query
        return {doc_id: float(similarities[i]) for i, doc_id in enumerate(self.ids)}

    def search(
        self, query: np.ndarray, top_k: int, only: set[str] | None = None
    ) -> list[tuple[str, float]]:
        """top_k najbardziej podobnych dokumentów; `only` zawęża wybór do podanych ID."""
        similarities = self.vectors @ query
        positions = (
            np.arange(len(self.ids))
            if only is None
            else np.array([self._position[i] for i in only if i in self._position], dtype=int)
        )
        if positions.size == 0:
            return []
        best = positions[np.argsort(-similarities[positions], kind="stable")[:top_k]]
        return [(self.ids[i], float(similarities[i])) for i in best]


def fingerprint(documents: list[SearchDocument], embedder: Embedder) -> str:
    digest = hashlib.sha256(embedder.fingerprint.encode())
    for document in documents:
        digest.update(b"\0" + document.id.encode() + b"\0" + document.text.encode())
    return digest.hexdigest()[:16]


def build_index(
    name: str,
    documents: list[SearchDocument],
    embedder: Embedder,
    cache_dir: Path | None,
) -> VectorIndex:
    """Wczytuje indeks z cache albo liczy go i zapisuje. cache_dir=None: bez zapisu (testy)."""
    ids = [document.id for document in documents]
    cache_file = cache_dir / f"{name}-{fingerprint(documents, embedder)}.npz" if cache_dir else None

    if cache_file is not None and cache_file.is_file():
        with np.load(cache_file) as stored:
            if list(stored["ids"]) == ids:
                logger.info("Indeks %s wczytany z %s", name, cache_file.name)
                return VectorIndex(ids, stored["vectors"])

    started = time.perf_counter()
    vectors = embedder.encode_documents([document.text for document in documents])
    logger.info(
        "Indeks %s: %d dokumentów policzonych w %.1f s",
        name,
        len(documents),
        time.perf_counter() - started,
    )

    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        for old in cache_file.parent.glob(f"{name}-*.npz"):
            old.unlink()
        np.savez(cache_file, ids=np.array(ids), vectors=vectors)
    return VectorIndex(ids, vectors)

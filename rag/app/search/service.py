"""Krok 4 wyszukiwania: od pytania użytkownika do listy technik.

Zagrożenie i incydent (threat, incident):
    pytanie -> wektor -> top_k najbliższych technik.

Komponent (component) - dwa kroki, bo opis urządzenia nie opisuje ataku:
    1. pytanie -> wektor -> 3 najbliższe assety (np. PLC, Safety Controller, DCS Controller),
    2. techniki, które według ATT&CK celują w te assety (relacja targets),
       uszeregowane według podobieństwa do pytania.
    Bierzemy 3 assety, a nie 1, bo w badaniach pierwszy asset był trafny tylko w 57-71%
    przypadków, a w pierwszej piątce - prawie zawsze. Frontend może poprosić użytkownika
    o potwierdzenie assetu.

Auto (czat, gdzie nie wiadomo, co użytkownik opisuje) - obie ścieżki naraz:
    połowa wyników z wyszukiwania bezpośredniego, reszta z drogi przez assety (bez powtórzeń).
    Samo połączenie i posortowanie nic by nie dało: obie ścieżki liczą to samo podobieństwo,
    więc najlepsze wyniki drogi przez assety są już wśród wyników bezpośrednich. Dopiero
    zarezerwowanie miejsc wprowadza techniki typowe dla rozpoznanego urządzenia. Z tak
    zebranej listy LLM wybiera te, które naprawdę pasują.

Wzbogacone (search_expanded, gdy LLM przygotował zapytania - app/llm/base.py, expand):
    osobne listy wyników dla: oryginalnego opisu, każdego zapytania od LLM i technik
    celujących we wskazane przez LLM urządzenia; listy łączymy metodą RRF (reciprocal rank
    fusion): technika dostaje 1/(60 + miejsce) z każdej listy, na której jest, i sortujemy po
    sumie. Liczy się miejsce, nie wartość podobieństwa, bo podobieństwa z różnych zapytań nie
    są porównywalne. Oryginalny opis zawsze jest jedną z list, więc wzbogacenie może dodać
    kandydatów, ale nie zgubi tych, które znalazłoby zwykłe wyszukiwanie wysoko.
"""

import numpy as np

from app.attack.knowledge_base import KnowledgeBase
from app.attack.models import Ref
from app.search.embedder import Embedder
from app.search.index import VectorIndex
from app.search.schemas import AssetHit, InputType, SearchRequest, SearchResponse, TechniqueHit


class SearchService:
    def __init__(
        self,
        kb: KnowledgeBase,
        embedder: Embedder,
        technique_index: VectorIndex,
        asset_index: VectorIndex,
        asset_candidates: int = 3,
    ) -> None:
        self._kb = kb
        self._embedder = embedder
        self._techniques = technique_index
        self._assets = asset_index
        self._asset_candidates = asset_candidates

    def search(self, request: SearchRequest) -> SearchResponse:
        query = self._embedder.encode_query(request.text)
        return self._search_with_vector(request, query)

    def _search_with_vector(self, request: SearchRequest, query: np.ndarray) -> SearchResponse:
        if request.input_type in (InputType.COMPONENT, InputType.AUTO):
            asset_hits = self._find_assets(query)
            matched = {hit.id for hit in asset_hits}
            candidates = {
                technique.id
                for asset_id in matched
                for technique in self._kb.techniques(asset_id=asset_id)
            }
            via_assets = self._techniques.search(query, request.top_k, only=candidates)
            if request.input_type == InputType.COMPONENT:
                ranked = via_assets
            else:
                ranked = self._mix(
                    self._techniques.search(query, request.top_k), via_assets, request.top_k
                )
        else:
            asset_hits = []
            matched = set()
            ranked = self._techniques.search(query, request.top_k)

        return SearchResponse(
            input_type=request.input_type,
            attack_version=self._kb.info.version,
            assets=asset_hits,
            techniques=[self._technique_hit(tid, score, matched) for tid, score in ranked],
        )

    def search_expanded(
        self,
        request: SearchRequest,
        queries: list[str],
        asset_ids: list[str],
        effective_input_type: InputType | None = None,
    ) -> SearchResponse:
        base_vector = self._embedder.encode_query(request.text)
        resolved_type = effective_input_type or request.input_type

        targeted: set[str] = set()
        if asset_ids:
            targeted = {
                technique.id
                for asset_id in asset_ids
                for technique in self._kb.techniques(asset_id=asset_id)
            }
            asset_scores = self._assets.scores(base_vector)
            assets = [
                AssetHit(
                    id=asset.id,
                    name=asset.name,
                    url=asset.url,
                    score=round(asset_scores.get(asset.id, 0.0), 4),
                )
                for asset in (self._kb.asset(asset_id) for asset_id in asset_ids)
            ]
        else:
            # Krok 1 świadomie zwrócił brak konkretnego urządzenia — nie nadpisujemy tego
            # wymuszonymi wynikami z trybu auto.
            assets = []

        # Dla opisu urządzenia (component) zawężamy szukanie do technik celujących w assety.
        restrict = targeted if (resolved_type == InputType.COMPONENT and targeted) else None

        vectors = [base_vector]
        rankings: list[list[tuple[str, float]]] = [
            self._techniques.search(base_vector, request.top_k, only=restrict)
        ]
        for query in queries:
            vector = self._embedder.encode_query(query)
            vectors.append(vector)
            rankings.append(self._techniques.search(vector, request.top_k, only=restrict))

        if targeted and restrict is None:
            centroid = np.sum(vectors, axis=0)
            centroid = centroid / (np.linalg.norm(centroid) or 1.0)
            rankings.append(self._techniques.search(centroid, request.top_k, only=targeted))

        fused = self._fuse(rankings, request.top_k) if len(rankings) > 1 else rankings[0]
        matched = {asset.id for asset in assets}
        return SearchResponse(
            input_type=request.input_type,
            attack_version=self._kb.info.version,
            assets=assets,
            techniques=[self._technique_hit(tid, score, matched) for tid, score in fused],
        )

    @staticmethod
    def _fuse(rankings: list[list[tuple[str, float]]], top_k: int, k: int = 60):
        """RRF: suma 1/(k + miejsce) po listach; obok zostaje najwyższe podobieństwo."""
        fused: dict[str, float] = {}
        best: dict[str, float] = {}
        for ranking in rankings:
            for position, (technique_id, score) in enumerate(ranking, start=1):
                fused[technique_id] = fused.get(technique_id, 0.0) + 1.0 / (k + position)
                best[technique_id] = max(best.get(technique_id, score), score)
        order = sorted(fused, key=lambda tid: (-fused[tid], -best[tid]))[:top_k]
        return [(technique_id, best[technique_id]) for technique_id in order]

    @staticmethod
    def _mix(
        direct: list[tuple[str, float]], via_assets: list[tuple[str, float]], top_k: int
    ) -> list[tuple[str, float]]:
        """Połowa miejsc dla wyników bezpośrednich, reszta dla drogi przez assety."""
        chosen = dict(direct[: (top_k + 1) // 2])
        for source in (via_assets, direct):  # gdy assetowych zabraknie, dopełniamy bezpośrednimi
            for technique_id, score in source:
                if len(chosen) >= top_k:
                    break
                chosen.setdefault(technique_id, score)
        return sorted(chosen.items(), key=lambda item: item[1], reverse=True)

    def _find_assets(self, query) -> list[AssetHit]:
        hits = []
        for asset_id, score in self._assets.search(query, self._asset_candidates):
            asset = self._kb.asset(asset_id)
            hits.append(
                AssetHit(id=asset.id, name=asset.name, url=asset.url, score=round(score, 4))
            )
        return hits

    def _technique_hit(self, technique_id: str, score: float, matched: set[str]) -> TechniqueHit:
        technique = self._kb.technique(technique_id)
        return TechniqueHit(
            id=technique.id,
            name=technique.display_name,
            url=technique.url,
            tactics=technique.tactics,
            score=round(score, 4),
            matched_assets=[Ref(id=a.id, name=a.name) for a in technique.assets if a.id in matched],
        )

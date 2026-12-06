"""Analiza opisu: wyszukiwanie wektorowe + LLM.

    opis użytkownika
        -> LLM, krok 1 (opcjonalny): jak rozumie opis, typy urządzeń, zapytania po angielsku
        -> wyszukiwanie: 20 kandydatów, z wzbogaceniem - z kilku zapytań naraz (RRF)
        -> LLM, krok 2: wybiera 0-5 pasujących i uzasadnia
        -> walidacja: tylko ID z listy kandydatów, bez powtórzeń
        -> dane z bazy ATT&CK: nazwa, taktyki, link, detekcje, mitygacje

Gdy LLM nie jest skonfigurowany albo nie odpowie, użytkownik i tak dostaje odpowiedź:
pierwsze wyniki wyszukiwania, z informacją, że wyjaśnienie jest niedostępne. Gdy zawiedzie
tylko krok 1, szukamy po samym opisie, jak bez wzbogacenia.
"""

import logging

from app.analyze.schemas import (
    AnalyzedDetection,
    AnalyzedMitigation,
    AnalyzedTechnique,
    AnalyzeRequest,
    AnalyzeResponse,
    LLMInfo,
    LLMStatus,
    QueryInfo,
)
from app.attack.knowledge_base import KnowledgeBase
from app.llm.base import Candidate, HistoryTurn, LLMClient, LLMError, QueryExpansion
from app.llm.prompt import MAX_SELECTED, detect_language
from app.search.schemas import InputType, SearchRequest, SearchResponse, TechniqueHit
from app.search.service import SearchService

logger = logging.getLogger(__name__)

FALLBACK_TOP = 5  # ile wyników wyszukiwania pokazać, gdy LLM nie działa
MAX_MITIGATIONS = 5


class AnalyzeService:
    def __init__(
        self,
        kb: KnowledgeBase,
        search: SearchService,
        llm: LLMClient | None,
        candidates: int = 20,
        expand: bool = True,
    ) -> None:
        self._kb = kb
        self._search = search
        self._llm = llm
        self._candidates = candidates
        self._expand = expand
        self._asset_ids = {asset.name: asset.id for asset in kb.assets()}

    def find_candidates(
        self, request: AnalyzeRequest
    ) -> tuple[SearchResponse, QueryExpansion | None]:
        """Kandydaci dla LLM: zwykłe wyszukiwanie albo (z krokiem 1) wzbogacone."""
        search_request = SearchRequest(
            text=request.text, input_type=request.input_type, top_k=self._candidates
        )
        history = self._history(request)
        expansion = None
        if self._llm is not None and request.use_llm and request.expand and self._expand:
            try:
                expansion = self._llm.expand(request.text, list(self._asset_ids), history)
            except LLMError as error:
                logger.warning("Wzbogacenie opisu nie powiodło się, szukam po opisie: %s", error)
        if expansion is None:
            return self._search.search(search_request), None
        asset_ids = [self._asset_ids[name] for name in expansion.assets if name in self._asset_ids]
        effective_input_type = (
            InputType(expansion.input_type)
            if request.input_type == InputType.AUTO
            else request.input_type
        )
        found = self._search.search_expanded(
            search_request, expansion.queries, asset_ids, effective_input_type
        )
        return found, expansion

    def analyze(self, request: AnalyzeRequest) -> AnalyzeResponse:
        found, expansion = self.find_candidates(request)
        hits = found.techniques
        history = self._history(request)
        # W czacie rodzaj opisu jest nieznany (auto); po kroku 1 znamy ocenę modelu.
        input_type = request.input_type.value
        if expansion is not None and request.input_type == InputType.AUTO:
            input_type = expansion.input_type
        reasons: dict[str, str] = {}
        language = detect_language(request.text)

        if self._llm is None or not request.use_llm:
            disabled_message = (
                "Language model is not configured: showing search results."
                if language == "en"
                else "Model językowy nie jest skonfigurowany: pokazano wyniki wyszukiwania."
            )
            llm = LLMInfo(
                status=LLMStatus.DISABLED,
                model=None,
                summary=None,
                message=(
                    disabled_message
                    if request.use_llm
                    else None  # użytkownik sam wybrał samo wyszukiwanie
                ),
            )
            chosen = hits[:FALLBACK_TOP]
        elif not hits:
            llm = LLMInfo(status=LLMStatus.OK, model=self._llm.model, summary=None, message=None)
            chosen = []
        else:
            try:
                result = self._llm.select(
                    request.text, input_type, [self._candidate(h) for h in hits], history
                )
            except LLMError as error:
                logger.warning("LLM niedostępny, zwracam same wyniki wyszukiwania: %s", error)
                error_message = (
                    "Language model is temporarily unavailable: showing search results."
                    if language == "en"
                    else "Model językowy chwilowo nie odpowiada: pokazano wyniki wyszukiwania."
                )
                llm = LLMInfo(
                    status=LLMStatus.ERROR,
                    model=self._llm.model,
                    summary=None,
                    message=error_message,
                )
                chosen = hits[:FALLBACK_TOP]
            else:
                reasons = self._validated(result.selections, {h.id for h in hits})
                by_id = {h.id: h for h in hits}
                chosen = [by_id[technique_id] for technique_id in reasons]
                llm = LLMInfo(
                    status=LLMStatus.OK,
                    model=result.model,
                    summary=result.summary,
                    message=None,
                    tokens_in=_total(result.tokens_in, expansion and expansion.tokens_in),
                    tokens_out=_total(result.tokens_out, expansion and expansion.tokens_out),
                )

        return AnalyzeResponse(
            input_type=request.input_type,
            attack_version=found.attack_version,
            language=language,
            assets=found.assets,
            llm=llm,
            query=self._query_info(expansion),
            techniques=[self._analyzed(hit, reasons.get(hit.id)) for hit in chosen],
            candidates=hits,
        )

    def _query_info(self, expansion: QueryExpansion | None) -> QueryInfo | None:
        if expansion is None:
            return None
        return QueryInfo(
            interpretation=expansion.interpretation,
            input_type=InputType(expansion.input_type),
            assets=expansion.assets,
            queries=expansion.queries,
        )

    def _validated(self, selections, allowed: set[str]) -> dict[str, str]:
        """ID z listy kandydatów, bez powtórzeń, najwyżej MAX_SELECTED, w kolejności modelu."""
        reasons: dict[str, str] = {}
        for selection in selections:
            if selection.id not in allowed:
                logger.warning("LLM zwrócił ID spoza kandydatów: %s (odrzucone)", selection.id)
                continue
            if selection.id not in reasons and len(reasons) < MAX_SELECTED:
                reasons[selection.id] = selection.reason.strip()
        return reasons

    def _candidate(self, hit: TechniqueHit) -> Candidate:
        technique = self._kb.technique(hit.id)
        return Candidate(
            id=technique.id,
            name=technique.display_name,
            tactics=[tactic.name for tactic in technique.tactics],
            description=technique.description,
        )

    def _analyzed(self, hit: TechniqueHit, reason: str | None) -> AnalyzedTechnique:
        technique = self._kb.technique(hit.id)
        mitigations = []
        for mitigation_ref in technique.mitigations[:MAX_MITIGATIONS]:
            details = self._kb.mitigation(mitigation_ref.id)
            mitigations.append(
                AnalyzedMitigation(
                    id=mitigation_ref.id,
                    name=mitigation_ref.name,
                    url=details.url,
                    how=mitigation_ref.how,
                    standards=details.standards,
                )
            )
        return AnalyzedTechnique(
            id=hit.id,
            name=hit.name,
            url=hit.url,
            tactics=hit.tactics,
            score=hit.score,
            matched_assets=hit.matched_assets,
            reason=reason,
            mitigations=mitigations,
            detections=[
                AnalyzedDetection(id=d.id, name=d.name, url=d.url)
                for d in technique.detection_strategies
            ],
        )

    @staticmethod
    def _history(request: AnalyzeRequest) -> list[HistoryTurn] | None:
        if not request.history:
            return None
        return [HistoryTurn(role=turn.role, content=turn.content) for turn in request.history]


def _total(*counts: int | None) -> int | None:
    known = [count for count in counts if count]
    return sum(known) if known else None

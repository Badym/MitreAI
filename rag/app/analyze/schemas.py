from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.attack.models import Ref
from app.search.schemas import AssetHit, InputType, TechniqueHit


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)
    ]


class AnalyzeRequest(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
    input_type: InputType = InputType.THREAT
    use_llm: bool = True  # false: same wyniki wyszukiwania, bez wysyłania opisu do Gemini
    # true: przed wyszukiwaniem LLM przeformułowuje opis (drugie zapytanie do Gemini);
    # działa tylko z use_llm i gdy serwis ma włączone RAG_QUERY_EXPANSION
    expand: bool = True
    # Opcjonalna historia wcześniejszych wiadomości z rozmowy (kontekst dla dopytań).
    history: list[HistoryMessage] = Field(default_factory=list, max_length=20)


class LLMStatus(StrEnum):
    OK = "ok"  # model wybrał techniki i je uzasadnił
    DISABLED = "disabled"  # brak klucza albo use_llm=false: same wyniki wyszukiwania
    ERROR = "error"  # model nie odpowiedział: same wyniki wyszukiwania


class LLMInfo(BaseModel):
    status: LLMStatus
    model: str | None
    summary: str | None  # ogólna ocena od modelu
    message: str | None  # dla użytkownika, gdy status != ok
    tokens_in: int | None = None
    tokens_out: int | None = None


class QueryInfo(BaseModel):
    """Jak LLM zrozumiał opis przed wyszukiwaniem (krok wzbogacenia)."""

    interpretation: str
    input_type: InputType  # component, threat albo incident - ocena modelu
    assets: list[str]  # typy urządzeń wskazane przez model (nazwy z ATT&CK)
    queries: list[str]  # zapytania po angielsku, którymi dodatkowo szukano


class AnalyzedMitigation(BaseModel):
    id: str
    name: str
    url: str = ""
    how: str = ""
    standards: list[str] = []


class AnalyzedDetection(BaseModel):
    id: str
    name: str
    url: str = ""


class AnalyzedTechnique(BaseModel):
    id: str
    name: str
    url: str
    tactics: list[Ref]
    score: float  # podobieństwo z wyszukiwania (patrz TechniqueHit.score)
    matched_assets: list[Ref]
    reason: str | None  # uzasadnienie od modelu; None, gdy LLM nie działał
    mitigations: list[AnalyzedMitigation]  # z bazy ATT&CK, nie od modelu
    detections: list[AnalyzedDetection] = []  # strategie wykrywania z bazy ATT&CK


class AnalyzeResponse(BaseModel):
    input_type: InputType
    attack_version: str
    language: str | None = None  # wykryty język opisu, np. "pl" albo "en"
    assets: list[AssetHit]
    llm: LLMInfo
    query: QueryInfo | None = None  # None: szukano tylko po oryginalnym opisie
    # Wynik dla użytkownika: wybór modelu albo (bez modelu) pierwsze wyniki wyszukiwania.
    techniques: list[AnalyzedTechnique]
    # Wszyscy kandydaci z wyszukiwania, których widział model - do wglądu i oceny.
    candidates: list[TechniqueHit]

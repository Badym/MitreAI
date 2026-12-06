"""Interfejs warstwy LLM.

LLM występuje w dwóch krokach, a wyszukiwanie wektorowe jest pomiędzy nimi:

1. expand() - przed wyszukiwaniem: zamienia opis użytkownika (potoczny, po polsku, z nazwami
   produktów) na to, czego potrzebuje wyszukiwarka: rodzaj opisu, typy urządzeń z listy MITRE
   (np. „Siemens S7-1500” -> PLC) i 1-3 krótkie zapytania po angielsku słownictwem ATT&CK.
   Model niczego tu nie wybiera z bazy, tylko przeformułowuje pytanie.
2. select() - po wyszukiwaniu: z kandydatów wybiera te, które naprawdę pasują do opisu
   (zwykle 1-5 z 20), i dla każdej pisze krótkie uzasadnienie w języku użytkownika.

Reszta serwisu zna tylko LLMClient. Gemini to jedna implementacja; lokalny model
(np. Bielik przez Ollamę) albo NVIDIA to kolejne klasy z tymi samymi metodami expand() i select().
"""

from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class HistoryTurn:
    """Poprzednia wiadomość z rozmowy przekazywana jako kontekst do dopytań."""

    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Candidate:
    """Technika pokazana modelowi. Tekst pochodzi z bazy ATT&CK, nie od modelu."""

    id: str
    name: str
    tactics: list[str]
    description: str


@dataclass(frozen=True)
class Selection:
    id: str
    reason: str


@dataclass(frozen=True)
class LLMResult:
    selections: list[Selection]
    summary: str
    model: str
    language: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None


@dataclass(frozen=True)
class QueryExpansion:
    """Wynik kroku 1: jak model zrozumiał opis i czego szukać."""

    interpretation: str  # jedno zdanie w języku użytkownika, pokazywane w czacie
    input_type: str  # component, threat albo incident
    assets: list[str]  # nazwy typów urządzeń dokładnie z listy MITRE (wymusza je schemat)
    queries: list[str]  # 1-3 zapytania po angielsku, każde o jednym zachowaniu atakującego
    language: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None


class LLMError(Exception):
    """Model nie odpowiedział albo odpowiedział w złym formacie; serwis wtedy pokazuje
    same wyniki wyszukiwania."""


class LLMClient(Protocol):
    @property
    def model(self) -> str: ...

    def expand(
        self,
        text: str,
        asset_names: list[str],
        history: list[HistoryTurn] | None = None,
    ) -> QueryExpansion: ...

    def select(
        self,
        text: str,
        input_type: str,
        candidates: list[Candidate],
        history: list[HistoryTurn] | None = None,
    ) -> LLMResult: ...

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.attack.models import Ref


class InputType(StrEnum):
    COMPONENT = "component"  # opis urządzenia lub systemu: "PLC Siemens S7-1500 w oczyszczalni"
    THREAT = "threat"  # opis możliwego ataku: "ktoś może wgrać zmieniony program do sterownika"
    INCIDENT = "incident"  # opis tego, co się stało: "HMI pokazywało normę, a zawór się otworzył"
    AUTO = "auto"  # nie wiadomo (np. czat): obie ścieżki naraz, połowa wyników z każdej


class SearchRequest(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
    input_type: InputType = InputType.THREAT
    top_k: int = Field(default=10, ge=1, le=50)


class AssetHit(BaseModel):
    id: str
    name: str
    url: str
    score: float


class TechniqueHit(BaseModel):
    id: str
    name: str
    url: str
    tactics: list[Ref]
    # Podobieństwo pytania do dokumentu techniki (cosinus, zwykle 0.3-0.7). To NIE jest
    # prawdopodobieństwo: służy do porządkowania wyników, nie do mówienia „na 62% pasuje”.
    score: float
    # Tylko dla component i auto: które z rozpoznanych assetów są celem tej techniki.
    matched_assets: list[Ref]


class SearchResponse(BaseModel):
    input_type: InputType
    attack_version: str
    assets: list[AssetHit]  # puste dla threat i incident
    techniques: list[TechniqueHit]

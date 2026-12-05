"""Obiekty wiedzy ATT&CK for ICS po oczyszczeniu z formatu STIX.

Wszystkie ID to ID z ATT&CK (T0843, TA0108, A0003, M0947...), nie wewnętrzne ID STIX.
Teksty są oczyszczone: bez znaczników (Citation: ...) i bez linków Markdown.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class Ref(Frozen):
    """Krótkie odwołanie do innego obiektu: ID i nazwa."""

    id: str
    name: str


class Tactic(Frozen):
    id: str
    name: str
    shortname: str
    description: str
    url: str
    order: int  # kolejność kolumny w macierzy ATT&CK for ICS, od 1


class RelatedAsset(Frozen):
    name: str
    description: str


class Asset(Frozen):
    id: str
    name: str
    description: str
    url: str
    sectors: list[str]
    platforms: list[str]
    related_assets: list[RelatedAsset]
    techniques: list[Ref]


class Mitigation(Frozen):
    id: str
    name: str
    description: str
    url: str
    standards: list[str]  # np. "IEC 62443-3-3:2013 - SR 5.4", "NIST SP 800-53 Rev. 5 - SI-3"
    techniques: list[Ref]


class MitigationRef(Frozen):
    id: str
    name: str
    how: str  # jak ta mitygacja ogranicza konkretnie tę technikę


class DetectionRef(Ref):
    url: str = ""


class SourceKind(StrEnum):
    GROUP = "group"
    SOFTWARE = "software"
    CAMPAIGN = "campaign"


class ProcedureSource(Frozen):
    """Grupa APT, złośliwe oprogramowanie albo kampania (incydent) opisane w ATT&CK."""

    id: str
    name: str
    kind: SourceKind
    description: str
    url: str
    aliases: list[str]


class ProcedureExample(Frozen):
    """Opis, jak konkretna grupa, malware albo kampania użyła techniki."""

    source: Ref
    kind: SourceKind
    description: str


class Technique(Frozen):
    id: str
    name: str
    description: str
    url: str
    tactics: list[Ref]
    platforms: list[str]
    is_subtechnique: bool
    parent: Ref | None
    subtechniques: list[Ref]
    assets: list[Ref]
    mitigations: list[MitigationRef]
    detection_strategies: list[DetectionRef]
    procedures: list[ProcedureExample]

    @property
    def display_name(self) -> str:
        """Nazwa techniki z nazwą rodzica dla podtechnik (część podtechnik dzieli tę samą nazwę)."""
        return f"{self.parent.name}: {self.name}" if self.parent else self.name


class RetiredStatus(StrEnum):
    REVOKED = "revoked"  # zastąpiona inną techniką
    DEPRECATED = "deprecated"  # wycofana bez następcy


class RetiredTechnique(Frozen):
    """Technika, której nie ma już w aktualnej wersji; przydaje się do starych raportów."""

    id: str
    name: str
    status: RetiredStatus
    replaced_by: Ref | None


class AttackInfo(Frozen):
    domain: str
    version: str
    modified: datetime
    tactics: int
    techniques: int
    subtechniques: int
    assets: int
    mitigations: int
    procedure_sources: int
    retired_techniques: int

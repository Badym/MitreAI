from collections.abc import Iterable
from dataclasses import dataclass

from app.attack.models import (
    Asset,
    AttackInfo,
    Mitigation,
    ProcedureSource,
    RetiredTechnique,
    Tactic,
    Technique,
)
from app.core.exceptions import NotFoundError


def _normalize(attack_id: str) -> str:
    return attack_id.strip().upper()


@dataclass(frozen=True)
class KnowledgeBase:
    """Cała wiedza ATT&CK for ICS jednej wersji, w pamięci, tylko do odczytu.

    Powstaje raz przy starcie serwisu (app.attack.parser.load_knowledge_base).
    Słowniki są kluczowane ID z ATT&CK; listy zwracane są posortowane.
    """

    info: AttackInfo
    tactics_by_id: dict[str, Tactic]
    techniques_by_id: dict[str, Technique]
    assets_by_id: dict[str, Asset]
    mitigations_by_id: dict[str, Mitigation]
    sources_by_id: dict[str, ProcedureSource]
    retired_by_id: dict[str, RetiredTechnique]

    # Taktyki

    def tactics(self) -> list[Tactic]:
        return sorted(self.tactics_by_id.values(), key=lambda tactic: tactic.order)

    def tactic(self, tactic_id: str) -> Tactic:
        return self._get(self.tactics_by_id, tactic_id, "taktyki")

    # Techniki

    def techniques(
        self,
        tactic_id: str | None = None,
        asset_id: str | None = None,
        include_subtechniques: bool = True,
    ) -> list[Technique]:
        result: Iterable[Technique] = self.techniques_by_id.values()
        if tactic_id is not None:
            tactic = self.tactic(tactic_id)
            result = [t for t in result if any(ref.id == tactic.id for ref in t.tactics)]
        if asset_id is not None:
            asset = self.asset(asset_id)
            result = [t for t in result if any(ref.id == asset.id for ref in t.assets)]
        if not include_subtechniques:
            result = [t for t in result if not t.is_subtechnique]
        return sorted(result, key=lambda technique: technique.id)

    def technique(self, technique_id: str) -> Technique:
        key = _normalize(technique_id)
        if key not in self.techniques_by_id and key in self.retired_by_id:
            retired = self.retired_by_id[key]
            hint = f", zastąpiona przez {retired.replaced_by.id}" if retired.replaced_by else ""
            raise NotFoundError(f"Technika {key} jest wycofana z ATT&CK ({retired.status}{hint})")
        return self._get(self.techniques_by_id, key, "techniki")

    def retired_techniques(self) -> list[RetiredTechnique]:
        return sorted(self.retired_by_id.values(), key=lambda technique: technique.id)

    # Assety, mitygacje, źródła procedur

    def assets(self) -> list[Asset]:
        return sorted(self.assets_by_id.values(), key=lambda asset: asset.id)

    def asset(self, asset_id: str) -> Asset:
        return self._get(self.assets_by_id, asset_id, "assetu")

    def mitigations(self) -> list[Mitigation]:
        return sorted(self.mitigations_by_id.values(), key=lambda mitigation: mitigation.id)

    def mitigation(self, mitigation_id: str) -> Mitigation:
        return self._get(self.mitigations_by_id, mitigation_id, "mitygacji")

    def sources(self) -> list[ProcedureSource]:
        return sorted(self.sources_by_id.values(), key=lambda source: source.id)

    def source(self, source_id: str) -> ProcedureSource:
        return self._get(self.sources_by_id, source_id, "grupy, oprogramowania ani kampanii")

    @staticmethod
    def _get[T](items: dict[str, T], attack_id: str, what: str) -> T:
        key = _normalize(attack_id)
        try:
            return items[key]
        except KeyError:
            raise NotFoundError(f"Nie ma {what} o ID {key}") from None

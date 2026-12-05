"""Zamiana pliku STIX 2.1 z ATT&CK for ICS na KnowledgeBase.

W pliku STIX każdy obiekt ma typ (attack-pattern = technika, x-mitre-asset = asset itd.),
a powiązania między obiektami są osobnymi obiektami typu relationship:

    technika   --targets-->          asset
    mitygacja  --mitigates-->        technika
    detekcja   --detects-->          technika
    grupa/malware/kampania --uses--> technika      (opis = przykład procedury)
    podtechnika --subtechnique-of--> technika
    stara technika --revoked-by-->   nowa technika

Obiekty i relacje oznaczone jako revoked albo x_mitre_deprecated pomijamy; wycofane techniki
trafiają tylko do retired_by_id, żeby dało się wyjaśnić, co się z nimi stało.
"""

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from app.attack.knowledge_base import KnowledgeBase
from app.attack.models import (
    Asset,
    AttackInfo,
    DetectionRef,
    Mitigation,
    MitigationRef,
    ProcedureExample,
    ProcedureSource,
    Ref,
    RelatedAsset,
    RetiredStatus,
    RetiredTechnique,
    SourceKind,
    Tactic,
    Technique,
)
from app.attack.source import verify_bundle
from app.attack.text import clean_text
from app.core.exceptions import DataError

StixObject = dict[str, Any]

SOURCE_KINDS = {
    "intrusion-set": SourceKind.GROUP,
    "malware": SourceKind.SOFTWARE,
    "tool": SourceKind.SOFTWARE,
    "campaign": SourceKind.CAMPAIGN,
}


def load_knowledge_base(path: Path, version: str) -> KnowledgeBase:
    """Sprawdza sumę kontrolną pliku i buduje z niego bazę wiedzy."""
    verify_bundle(path, version)
    with path.open(encoding="utf-8") as file:
        knowledge_base = parse_bundle(json.load(file))
    if knowledge_base.info.version != version:
        raise DataError(
            f"Plik {path.name} zawiera wersję {knowledge_base.info.version}, oczekiwano {version}"
        )
    return knowledge_base


def is_live(obj: StixObject) -> bool:
    return not obj.get("revoked", False) and not obj.get("x_mitre_deprecated", False)


def mitre_reference(obj: StixObject) -> dict[str, str] | None:
    for reference in obj.get("external_references", []):
        if reference.get("source_name") == "mitre-attack" and reference.get("external_id"):
            return reference
    return None


def attack_id(obj: StixObject) -> str | None:
    reference = mitre_reference(obj)
    return reference["external_id"] if reference else None


def attack_url(obj: StixObject) -> str:
    reference = mitre_reference(obj)
    return reference.get("url", "") if reference else ""


def parse_bundle(bundle: StixObject) -> KnowledgeBase:
    if bundle.get("type") != "bundle":
        raise DataError("To nie jest plik STIX bundle")
    return _Parser(bundle.get("objects", [])).build()


class _Parser:
    def __init__(self, objects: list[StixObject]) -> None:
        self.objects = objects
        self.by_stix_id = {obj["id"]: obj for obj in objects}

    def of_type(self, *types: str) -> list[StixObject]:
        return [
            obj for obj in self.objects if obj["type"] in types and is_live(obj) and attack_id(obj)
        ]

    def ref(self, stix_id: str) -> Ref:
        obj = self.by_stix_id[stix_id]
        return Ref(id=attack_id(obj) or "", name=obj["name"])

    def build(self) -> KnowledgeBase:
        collection = self._single("x-mitre-collection")
        matrix = self._single("x-mitre-matrix")

        tactics = self._tactics(matrix)
        tactic_by_shortname = {tactic.shortname: tactic for tactic in tactics}

        techniques = self.of_type("attack-pattern")
        assets = self.of_type("x-mitre-asset")
        mitigations = self.of_type("course-of-action")
        sources = self.of_type(*SOURCE_KINDS)
        detections = self.of_type("x-mitre-detection-strategy")

        live_ids = {obj["id"] for obj in techniques + assets + mitigations + sources + detections}
        links = self._relationships(live_ids)

        technique_models = [self._technique(obj, tactic_by_shortname, links) for obj in techniques]
        asset_models = [self._asset(obj, links) for obj in assets]
        mitigation_models = [self._mitigation(obj, links) for obj in mitigations]
        source_models = [self._source(obj) for obj in sources]
        live_technique_ids = {technique.id for technique in technique_models}
        retired = [item for item in self._retired(links) if item.id not in live_technique_ids]

        info = AttackInfo(
            domain=attack_id(matrix) or "ics-attack",
            version=collection.get("x_mitre_version", ""),
            modified=datetime.fromisoformat(collection["modified"].replace("Z", "+00:00")),
            tactics=len(tactics),
            techniques=sum(1 for t in technique_models if not t.is_subtechnique),
            subtechniques=sum(1 for t in technique_models if t.is_subtechnique),
            assets=len(asset_models),
            mitigations=len(mitigation_models),
            procedure_sources=len(source_models),
            retired_techniques=len(retired),
        )
        return KnowledgeBase(
            info=info,
            tactics_by_id={item.id: item for item in tactics},
            techniques_by_id={item.id: item for item in technique_models},
            assets_by_id={item.id: item for item in asset_models},
            mitigations_by_id={item.id: item for item in mitigation_models},
            sources_by_id={item.id: item for item in source_models},
            retired_by_id={item.id: item for item in retired},
        )

    def _single(self, stix_type: str) -> StixObject:
        found = [obj for obj in self.objects if obj["type"] == stix_type]
        if len(found) != 1:
            raise DataError(f"Oczekiwano jednego obiektu {stix_type}, jest {len(found)}")
        return found[0]

    def _tactics(self, matrix: StixObject) -> list[Tactic]:
        tactics = []
        for order, stix_id in enumerate(matrix.get("tactic_refs", []), start=1):
            obj = self.by_stix_id.get(stix_id)
            if obj is None or not is_live(obj):
                continue
            tactics.append(
                Tactic(
                    id=attack_id(obj) or "",
                    name=obj["name"],
                    shortname=obj["x_mitre_shortname"],
                    description=clean_text(obj.get("description")),
                    url=attack_url(obj),
                    order=order,
                )
            )
        return tactics

    def _relationships(self, live_ids: set[str]) -> dict[str, list[StixObject]]:
        """Relacje pogrupowane po typie; tylko aktywne i tylko między aktywnymi obiektami.

        Wyjątek: revoked-by z definicji łączy obiekt wycofany z jego następcą.
        """
        links: dict[str, list[StixObject]] = defaultdict(list)
        for obj in self.objects:
            if obj["type"] != "relationship" or not is_live(obj):
                continue
            kind = obj["relationship_type"]
            if kind == "revoked-by" or (
                obj["source_ref"] in live_ids and obj["target_ref"] in live_ids
            ):
                links[kind].append(obj)
        return links

    def _technique(
        self,
        obj: StixObject,
        tactic_by_shortname: dict[str, Tactic],
        links: dict[str, list[StixObject]],
    ) -> Technique:
        stix_id = obj["id"]
        tactics = [
            tactic_by_shortname[phase["phase_name"]]
            for phase in obj.get("kill_chain_phases", [])
            if phase.get("kill_chain_name") == "mitre-ics-attack"
            and phase["phase_name"] in tactic_by_shortname
        ]
        parents = [
            self.ref(rel["target_ref"])
            for rel in links["subtechnique-of"]
            if rel["source_ref"] == stix_id
        ]
        procedures = [
            ProcedureExample(
                source=self.ref(rel["source_ref"]),
                kind=SOURCE_KINDS[self.by_stix_id[rel["source_ref"]]["type"]],
                description=clean_text(rel.get("description")),
            )
            for rel in links["uses"]
            if rel["target_ref"] == stix_id
            and self.by_stix_id[rel["source_ref"]]["type"] in SOURCE_KINDS
        ]
        return Technique(
            id=attack_id(obj) or "",
            name=obj["name"],
            description=clean_text(obj.get("description")),
            url=attack_url(obj),
            tactics=[Ref(id=t.id, name=t.name) for t in sorted(tactics, key=lambda t: t.order)],
            platforms=sorted(obj.get("x_mitre_platforms", [])),
            is_subtechnique=obj.get("x_mitre_is_subtechnique", False),
            parent=parents[0] if parents else None,
            subtechniques=self._sorted_refs(
                rel["source_ref"]
                for rel in links["subtechnique-of"]
                if rel["target_ref"] == stix_id
            ),
            assets=self._sorted_refs(
                rel["target_ref"] for rel in links["targets"] if rel["source_ref"] == stix_id
            ),
            mitigations=sorted(
                (
                    MitigationRef(
                        **self.ref(rel["source_ref"]).model_dump(),
                        how=clean_text(rel.get("description")),
                    )
                    for rel in links["mitigates"]
                    if rel["target_ref"] == stix_id
                ),
                key=lambda mitigation: mitigation.id,
            ),
            detection_strategies=sorted(
                {
                    DetectionRef(
                        id=attack_id(self.by_stix_id[rel["source_ref"]]) or "",
                        name=self.by_stix_id[rel["source_ref"]]["name"],
                        url=attack_url(self.by_stix_id[rel["source_ref"]]),
                    )
                    for rel in links["detects"]
                    if rel["target_ref"] == stix_id
                },
                key=lambda detection: detection.id,
            ),
            procedures=sorted(procedures, key=lambda p: (p.kind, p.source.id)),
        )

    def _asset(self, obj: StixObject, links: dict[str, list[StixObject]]) -> Asset:
        return Asset(
            id=attack_id(obj) or "",
            name=obj["name"],
            description=clean_text(obj.get("description")),
            url=attack_url(obj),
            sectors=obj.get("x_mitre_sectors", []),
            platforms=sorted(obj.get("x_mitre_platforms", [])),
            related_assets=[
                RelatedAsset(name=item["name"], description=clean_text(item.get("description")))
                for item in obj.get("x_mitre_related_assets", [])
            ],
            techniques=self._sorted_refs(
                rel["source_ref"] for rel in links["targets"] if rel["target_ref"] == obj["id"]
            ),
        )

    def _mitigation(self, obj: StixObject, links: dict[str, list[StixObject]]) -> Mitigation:
        return Mitigation(
            id=attack_id(obj) or "",
            name=obj["name"],
            description=clean_text(obj.get("description")),
            url=attack_url(obj),
            standards=obj.get("labels", []),
            techniques=self._sorted_refs(
                rel["target_ref"] for rel in links["mitigates"] if rel["source_ref"] == obj["id"]
            ),
        )

    def _source(self, obj: StixObject) -> ProcedureSource:
        aliases = obj.get("aliases") or obj.get("x_mitre_aliases") or []
        return ProcedureSource(
            id=attack_id(obj) or "",
            name=obj["name"],
            kind=SOURCE_KINDS[obj["type"]],
            description=clean_text(obj.get("description")),
            url=attack_url(obj),
            aliases=[alias for alias in aliases if alias != obj["name"]],
        )

    def _retired(self, links: dict[str, list[StixObject]]) -> list[RetiredTechnique]:
        replacement = {rel["source_ref"]: rel["target_ref"] for rel in links["revoked-by"]}
        retired = []
        for obj in self.objects:
            if obj["type"] != "attack-pattern" or is_live(obj) or not attack_id(obj):
                continue
            target = self.by_stix_id.get(replacement.get(obj["id"], ""))
            replaced_by = (
                Ref(id=attack_id(target) or "", name=target["name"])
                if target is not None and is_live(target)
                else None
            )
            retired.append(
                RetiredTechnique(
                    id=attack_id(obj) or "",
                    name=obj["name"],
                    status=RetiredStatus.REVOKED
                    if obj.get("revoked")
                    else RetiredStatus.DEPRECATED,
                    replaced_by=replaced_by,
                )
            )
        return retired

    def _sorted_refs(self, stix_ids) -> list[Ref]:
        return sorted({self.ref(stix_id) for stix_id in stix_ids}, key=lambda ref: ref.id)

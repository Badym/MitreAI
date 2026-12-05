from fastapi import APIRouter

from app.attack.models import (
    Asset,
    AttackInfo,
    Mitigation,
    ProcedureSource,
    RetiredTechnique,
    Tactic,
    Technique,
)
from app.dependencies import KnowledgeBaseDep

router = APIRouter(prefix="/attack", tags=["attack"])


@router.get("", summary="Wersja ATT&CK for ICS i liczba obiektów")
def get_info(kb: KnowledgeBaseDep) -> AttackInfo:
    return kb.info


@router.get("/tactics", summary="Taktyki w kolejności kolumn macierzy")
def list_tactics(kb: KnowledgeBaseDep) -> list[Tactic]:
    return kb.tactics()


@router.get("/tactics/{tactic_id}", summary="Szczegóły taktyki")
def get_tactic(kb: KnowledgeBaseDep, tactic_id: str) -> Tactic:
    return kb.tactic(tactic_id)


@router.get("/techniques", summary="Techniki, opcjonalnie tylko dla taktyki lub assetu")
def list_techniques(
    kb: KnowledgeBaseDep,
    tactic: str | None = None,
    asset: str | None = None,
    subtechniques: bool = True,
) -> list[Technique]:
    return kb.techniques(tactic_id=tactic, asset_id=asset, include_subtechniques=subtechniques)


@router.get("/techniques/retired", summary="Techniki wycofane i ich następcy")
def list_retired_techniques(kb: KnowledgeBaseDep) -> list[RetiredTechnique]:
    return kb.retired_techniques()


@router.get("/techniques/{technique_id}", summary="Szczegóły techniki")
def get_technique(kb: KnowledgeBaseDep, technique_id: str) -> Technique:
    return kb.technique(technique_id)


@router.get("/assets", summary="Assety, czyli typy urządzeń i systemów ICS")
def list_assets(kb: KnowledgeBaseDep) -> list[Asset]:
    return kb.assets()


@router.get("/assets/{asset_id}", summary="Szczegóły assetu z technikami, które go dotyczą")
def get_asset(kb: KnowledgeBaseDep, asset_id: str) -> Asset:
    return kb.asset(asset_id)


@router.get("/mitigations", summary="Mitygacje")
def list_mitigations(kb: KnowledgeBaseDep) -> list[Mitigation]:
    return kb.mitigations()


@router.get("/mitigations/{mitigation_id}", summary="Szczegóły mitygacji")
def get_mitigation(kb: KnowledgeBaseDep, mitigation_id: str) -> Mitigation:
    return kb.mitigation(mitigation_id)


@router.get("/sources", summary="Grupy, oprogramowanie i kampanie z przykładami procedur")
def list_sources(kb: KnowledgeBaseDep) -> list[ProcedureSource]:
    return kb.sources()


@router.get("/sources/{source_id}", summary="Szczegóły grupy, oprogramowania lub kampanii")
def get_source(kb: KnowledgeBaseDep, source_id: str) -> ProcedureSource:
    return kb.source(source_id)

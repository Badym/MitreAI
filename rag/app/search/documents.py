"""Krok 1 wyszukiwania: z czego składa się tekst, który model będzie porównywał z pytaniem.

Model embeddingów nie zna naszych obiektów, widzi tylko tekst. Dlatego dla każdej techniki
i każdego assetu budujemy jeden „dokument” - akapit, który opisuje obiekt możliwie pełnie:

    Program Download. Adversaries may perform a program download ...
    Tactics: Lateral Movement. Platforms: Embedded.
    Targeted assets: Programmable Logic Controller (PLC), Safety Controller, ...
    Procedure examples: During the 2026 Iranian Water Campaign, CyberAv3ngers used ...

Dlaczego te części:
- nazwa i opis - podstawowa treść techniki,
- taktyki, platformy, assety - słowa typu „PLC”, „controller”, „Embedded”, których użytkownik
  używa, opisując swoją sytuację, a których często brak w samym opisie techniki,
- przykłady procedur - jak technikę wykorzystano w prawdziwych atakach. Brzmią jak opisy
  incydentów, więc najbardziej przypominają pytania użytkowników. W badaniach podniosły
  nDCG@10 z 0.69 do 0.78 (EN). Uwaga: część scenariuszy testowych mogła być do nich podobna,
  więc zysk może być zawyżony - dlatego da się je wyłączyć (RAG_INCLUDE_PROCEDURES=false).

Ten sam układ tekstu był używany w badaniach (wariant „procedures”), więc wyniki są porównywalne.
"""

from dataclasses import dataclass

from app.attack.knowledge_base import KnowledgeBase
from app.attack.models import Asset, Technique

MAX_PROCEDURES = 5


@dataclass(frozen=True)
class SearchDocument:
    id: str  # ID z ATT&CK: T0843, A0003...
    text: str


def technique_text(technique: Technique, include_procedures: bool) -> str:
    # Podtechniki mają czasem tę samą nazwę ("Command Message" jest pod T1691 i T1692),
    # więc dopisujemy nazwę techniki nadrzędnej.
    name = f"{technique.parent.name}: {technique.name}" if technique.parent else technique.name
    parts = [f"{name}. {technique.description}"]
    parts.append("Tactics: " + ", ".join(tactic.name for tactic in technique.tactics) + ".")
    if technique.platforms:
        parts.append("Platforms: " + ", ".join(technique.platforms) + ".")
    if technique.assets:
        parts.append(
            "Targeted assets: " + ", ".join(asset.name for asset in technique.assets) + "."
        )
    procedures = [p.description for p in technique.procedures if p.description]
    if include_procedures and procedures:
        parts.append("Procedure examples: " + " ".join(procedures[:MAX_PROCEDURES]))
    return " ".join(parts)


def asset_text(asset: Asset) -> str:
    # Powiązane urządzenia ("Field VPN", "VPN terminator"...) to inne nazwy tego samego typu
    # sprzętu - pomagają rozpoznać asset, gdy użytkownik używa innego słowa.
    text = f"{asset.name}. {asset.description}"
    related = " ".join(f"{item.name}: {item.description}" for item in asset.related_assets)
    if related:
        text += " Related assets: " + related
    return text


def technique_documents(kb: KnowledgeBase, include_procedures: bool) -> list[SearchDocument]:
    return [
        SearchDocument(id=technique.id, text=technique_text(technique, include_procedures))
        for technique in kb.techniques()
    ]


def asset_documents(kb: KnowledgeBase) -> list[SearchDocument]:
    return [SearchDocument(id=asset.id, text=asset_text(asset)) for asset in kb.assets()]

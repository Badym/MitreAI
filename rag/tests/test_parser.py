import pytest

from app.attack.knowledge_base import KnowledgeBase
from app.attack.models import RetiredStatus, SourceKind
from app.attack.parser import parse_bundle
from app.attack.text import clean_text
from app.core.exceptions import DataError, NotFoundError


def test_clean_text_removes_citations_and_links() -> None:
    raw = "[Sandworm Team](https://x/G0034) used X. (Citation: A)\n\n\n  Next   line. "
    assert clean_text(raw) == "Sandworm Team used X.\n\nNext line."
    assert clean_text(None) == ""


def test_info(kb: KnowledgeBase) -> None:
    info = kb.info
    assert info.version == "99.0"
    assert (info.tactics, info.techniques, info.subtechniques) == (2, 1, 2)
    assert (info.assets, info.mitigations, info.procedure_sources) == (2, 1, 3)
    assert info.retired_techniques == 2


def test_tactics_follow_matrix_order(kb: KnowledgeBase) -> None:
    assert [(t.id, t.order) for t in kb.tactics()] == [("TA0104", 1), ("TA0106", 2)]


def test_technique_fields(kb: KnowledgeBase) -> None:
    technique = kb.technique("t0843 ")  # wielkość liter i spacje nie mają znaczenia
    assert technique.name == "Program Download"
    assert technique.description == "Adversaries may download a program.\n\nSecond paragraph."
    assert technique.url.endswith("/T0843")
    assert [t.id for t in technique.tactics] == ["TA0104", "TA0106"]
    assert technique.platforms == ["Embedded"]
    assert [a.id for a in technique.assets] == ["A0002", "A0003"]
    assert [s.id for s in technique.subtechniques] == ["T0843.001"]
    assert [d.id for d in technique.detection_strategies] == ["DET0001"]


def test_mitigation_link_keeps_technique_specific_text(kb: KnowledgeBase) -> None:
    (mitigation,) = kb.technique("T0843").mitigations
    assert mitigation.id == "M0800"
    assert mitigation.how == "Only engineers may download programs."
    assert [t.id for t in kb.mitigation("M0800").techniques] == ["T0843"]


def test_procedures_come_from_groups_software_and_campaigns(kb: KnowledgeBase) -> None:
    procedures = kb.technique("T0843").procedures
    assert [(p.kind, p.source.id) for p in procedures] == [
        (SourceKind.CAMPAIGN, "C0028"),
        (SourceKind.GROUP, "G0034"),
    ]
    assert procedures[1].description == "Sandworm Team pushed logic."
    assert kb.technique("T1692.002").procedures[0].kind == SourceKind.SOFTWARE


def test_deprecated_relationships_are_ignored(kb: KnowledgeBase) -> None:
    reporting = kb.technique("T1692.002")
    assert reporting.mitigations == []
    assert reporting.parent is None  # relacja subtechnique-of była deprecated


def test_subtechnique_has_parent(kb: KnowledgeBase) -> None:
    online_edit = kb.technique("T0843.001")
    assert online_edit.is_subtechnique
    assert online_edit.parent is not None and online_edit.parent.id == "T0843"


def test_assets_list_targeting_techniques_without_retired_ones(kb: KnowledgeBase) -> None:
    plc = kb.asset("A0003")
    assert [t.id for t in plc.techniques] == ["T0843"]  # T0809 jest wycofana
    assert plc.related_assets[0].description == "Generic"


def test_sources_drop_own_name_from_aliases(kb: KnowledgeBase) -> None:
    assert kb.source("G0034").aliases == ["ELECTRUM"]
    assert kb.source("S0604").aliases == ["CRASHOVERRIDE"]


def test_retired_techniques(kb: KnowledgeBase) -> None:
    retired = {r.id: r for r in kb.retired_techniques()}
    assert retired["T0856"].status == RetiredStatus.REVOKED
    assert retired["T0856"].replaced_by is not None
    assert retired["T0856"].replaced_by.id == "T1692.002"
    assert retired["T0809"].status == RetiredStatus.DEPRECATED
    assert retired["T0809"].replaced_by is None


def test_retired_technique_lookup_explains_replacement(kb: KnowledgeBase) -> None:
    with pytest.raises(NotFoundError, match="zastąpiona przez T1692.002"):
        kb.technique("T0856")
    with pytest.raises(NotFoundError, match="Nie ma techniki o ID T9999"):
        kb.technique("T9999")


def test_filters(kb: KnowledgeBase) -> None:
    assert [t.id for t in kb.techniques(tactic_id="TA0104")] == ["T0843", "T0843.001"]
    assert [t.id for t in kb.techniques(asset_id="A0002")] == ["T0843", "T1692.002"]
    assert [t.id for t in kb.techniques(include_subtechniques=False)] == ["T0843"]
    with pytest.raises(NotFoundError):
        kb.techniques(tactic_id="TA9999")


def test_rejects_non_bundle() -> None:
    with pytest.raises(DataError):
        parse_bundle({"type": "something-else"})

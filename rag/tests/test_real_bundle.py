"""Testy na prawdziwym ATT&CK for ICS 20.1. Liczby sprawdzone ręcznie w pliku 2026-12-01.

Po zmianie wersji (RAG_ATTACK_VERSION) te liczby trzeba przejrzeć i zaktualizować.
"""

from pathlib import Path

import pytest

from app.attack.knowledge_base import KnowledgeBase
from app.attack.source import verify_bundle
from app.core.exceptions import DataError, NotFoundError


def test_counts(real_kb: KnowledgeBase) -> None:
    info = real_kb.info
    assert info.version == "20.1"
    assert (info.tactics, info.techniques, info.subtechniques) == (12, 78, 26)
    assert (info.assets, info.mitigations, info.retired_techniques) == (18, 53, 11)


def test_program_download(real_kb: KnowledgeBase) -> None:
    technique = real_kb.technique("T0843")
    assert technique.name == "Program Download"
    assert [t.name for t in technique.tactics] == ["Lateral Movement"]
    assert "A0003" in {a.id for a in technique.assets}  # PLC
    assert {s.id for s in technique.subtechniques} == {"T0843.001", "T0843.002", "T0843.003"}
    assert technique.mitigations and technique.procedures


def test_every_technique_is_usable(real_kb: KnowledgeBase) -> None:
    for technique in real_kb.techniques():
        assert technique.description, technique.id
        assert technique.tactics, technique.id
        assert technique.url.startswith("https://attack.mitre.org/"), technique.id
        assert "(Citation:" not in technique.description, technique.id
        assert "](" not in technique.description, technique.id


def test_tactic_order_matches_matrix(real_kb: KnowledgeBase) -> None:
    names = [t.name for t in real_kb.tactics()]
    assert names[0] == "Initial Access" and names[-1] == "Impact"


def test_revoked_techniques_point_to_successors(real_kb: KnowledgeBase) -> None:
    with pytest.raises(NotFoundError, match="T1692.002"):
        real_kb.technique("T0856")  # Spoof Reporting Message -> Reporting Message
    with pytest.raises(NotFoundError, match="deprecated"):
        real_kb.technique("T0807")


def test_verify_bundle_rejects_changed_file(tmp_path: Path) -> None:
    changed = tmp_path / "ics-attack-20.1.json"
    changed.write_text("{}")
    with pytest.raises(DataError, match="SHA-256"):
        verify_bundle(changed, "20.1")
    with pytest.raises(DataError, match="Nieobsługiwana wersja"):
        verify_bundle(changed, "1.0")

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from app.attack.knowledge_base import KnowledgeBase
from app.search.documents import SearchDocument, technique_documents
from app.search.index import VectorIndex, build_index
from tests.fakes import HashingEmbedder

# Dokumenty


def test_technique_document_contains_context(kb: KnowledgeBase) -> None:
    text = {d.id: d.text for d in technique_documents(kb, include_procedures=True)}["T0843"]
    assert text.startswith("Program Download. Adversaries may download a program.")
    assert "Tactics: Execution, Impair Process Control." in text
    assert "Targeted assets: Human-Machine Interface (HMI), Programmable Logic" in text
    assert "Procedure examples: During the incident a program was downloaded." in text


def test_procedures_can_be_switched_off(kb: KnowledgeBase) -> None:
    text = {d.id: d.text for d in technique_documents(kb, include_procedures=False)}["T0843"]
    assert "Procedure examples" not in text


def test_subtechnique_document_names_parent(kb: KnowledgeBase) -> None:
    text = {d.id: d.text for d in technique_documents(kb, include_procedures=True)}["T0843.001"]
    assert text.startswith("Program Download: Online Edit.")


# Indeks


def test_index_returns_most_similar_first() -> None:
    index = VectorIndex(["a", "b", "c"], np.eye(3, dtype=np.float32))
    query = np.array([0.1, 0.9, 0.4], dtype=np.float32)
    assert [doc_id for doc_id, _ in index.search(query, top_k=2)] == ["b", "c"]
    assert [doc_id for doc_id, _ in index.search(query, top_k=5, only={"a", "c"})] == ["c", "a"]
    assert index.search(query, top_k=5, only=set()) == []


def test_index_is_cached_and_rebuilt_when_documents_change(tmp_path: Path) -> None:
    embedder = HashingEmbedder()
    documents = [SearchDocument("T1", "program download"), SearchDocument("T2", "spoof message")]

    first = build_index("techniques", documents, embedder, tmp_path)
    second = build_index("techniques", documents, embedder, tmp_path)
    assert embedder.documents_encoded == 2  # drugi raz wczytany z pliku, bez liczenia
    assert np.array_equal(first.vectors, second.vectors)

    changed = [*documents, SearchDocument("T3", "new technique")]
    build_index("techniques", changed, embedder, tmp_path)
    assert embedder.documents_encoded == 5  # zmiana treści = nowy indeks
    assert len(list(tmp_path.glob("techniques-*.npz"))) == 1  # stary plik usunięty


# Endpoint


def test_threat_search_ranks_matching_technique_first(client: TestClient) -> None:
    response = client.post(
        "/api/search", json={"text": "adversary may download a program", "top_k": 2}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["input_type"] == "threat"
    assert body["attack_version"] == "99.0"
    assert body["assets"] == []
    assert len(body["techniques"]) == 2
    first = body["techniques"][0]
    assert first["id"] == "T0843"
    assert [t["id"] for t in first["tactics"]] == ["TA0104", "TA0106"]
    assert first["matched_assets"] == []
    scores = [t["score"] for t in body["techniques"]]
    assert scores == sorted(scores, reverse=True)


def test_component_search_goes_through_assets(client: TestClient) -> None:
    # W testach asset_candidates=1: bierzemy tylko najlepszy asset.
    body = client.post(
        "/api/search",
        json={"text": "Human-Machine Interface HMI panel", "input_type": "component"},
    ).json()
    assert [a["id"] for a in body["assets"]] == ["A0002"]
    # Tylko techniki, które według ATT&CK celują w HMI:
    assert {t["id"] for t in body["techniques"]} == {"T0843", "T1692.002"}
    assert all(
        t["matched_assets"] == [{"id": "A0002", "name": "Human-Machine Interface (HMI)"}]
        for t in body["techniques"]
    )


def test_invalid_requests(client: TestClient) -> None:
    assert client.post("/api/search", json={"text": "   "}).status_code == 422
    assert client.post("/api/search", json={"text": "x", "top_k": 0}).status_code == 422
    assert client.post("/api/search", json={"text": "x", "input_type": "pc"}).status_code == 422


def test_auto_mixes_direct_results_with_asset_path(client: TestClient) -> None:
    # "program" trafia bezpośrednio w T0843; "HMI" rozpoznaje asset A0002 (asset_candidates=1).
    body = client.post(
        "/api/search",
        json={"text": "program download HMI panel", "input_type": "auto", "top_k": 3},
    ).json()
    assert [a["id"] for a in body["assets"]] == ["A0002"]
    ids = [t["id"] for t in body["techniques"]]
    assert ids[0] == "T0843"
    assert "T1692.002" in ids  # z drogi przez asset HMI
    assert len(ids) == len(set(ids)) == 3


def test_mix_reserves_half_for_asset_path() -> None:
    from app.search.service import SearchService

    direct = [("A", 0.9), ("B", 0.8), ("C", 0.7), ("D", 0.6)]
    via_assets = [("B", 0.8), ("X", 0.5), ("Y", 0.4)]
    assert SearchService._mix(direct, via_assets, 4) == [
        ("A", 0.9),
        ("B", 0.8),
        ("X", 0.5),
        ("Y", 0.4),
    ]
    # Gdy drogą przez assety nic nowego nie przyszło, dopełniamy bezpośrednimi:
    assert [i for i, _ in SearchService._mix(direct, [], 3)] == ["A", "B", "C"]

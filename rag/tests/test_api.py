from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "attack_version": "99.0"}


def test_info(client: TestClient) -> None:
    assert client.get("/api/attack").json()["techniques"] == 1


def test_technique(client: TestClient) -> None:
    body = client.get("/api/attack/techniques/T0843").json()
    assert body["name"] == "Program Download"
    assert body["mitigations"][0]["how"] == "Only engineers may download programs."


def test_techniques_filtered_by_asset(client: TestClient) -> None:
    body = client.get("/api/attack/techniques", params={"asset": "A0002"}).json()
    assert [t["id"] for t in body] == ["T0843", "T1692.002"]


def test_retired_route_is_not_taken_for_a_technique_id(client: TestClient) -> None:
    body = client.get("/api/attack/techniques/retired").json()
    assert {t["id"] for t in body} == {"T0809", "T0856"}


def test_not_found_has_polish_detail(client: TestClient) -> None:
    response = client.get("/api/attack/techniques/T0856")
    assert response.status_code == 404
    assert "zastąpiona przez T1692.002" in response.json()["detail"]
    assert client.get("/api/attack/assets/A9999").status_code == 404


def test_lists(client: TestClient) -> None:
    assert [t["id"] for t in client.get("/api/attack/tactics").json()] == ["TA0104", "TA0106"]
    assert len(client.get("/api/attack/assets").json()) == 2
    assert client.get("/api/attack/mitigations/M0800").json()["standards"] == [
        "IEC 62443-3-3:2013 - SR 2.1"
    ]
    assert client.get("/api/attack/sources/C0028").json()["kind"] == "campaign"

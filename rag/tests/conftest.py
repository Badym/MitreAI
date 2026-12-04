from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.attack.knowledge_base import KnowledgeBase
from app.attack.parser import load_knowledge_base, parse_bundle
from app.attack.source import bundle_path
from app.core.config import get_settings
from app.main import create_app
from app.services import Services, build_services
from tests.fakes import HashingEmbedder
from tests.stix_builder import build_bundle


@pytest.fixture
def kb() -> KnowledgeBase:
    return parse_bundle(build_bundle())


@pytest.fixture
def services(kb: KnowledgeBase) -> Services:
    return build_services(kb, HashingEmbedder(), index_dir=None, asset_candidates=1)


@pytest.fixture
def client(services: Services) -> Iterator[TestClient]:
    with TestClient(create_app(services)) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def real_kb() -> KnowledgeBase:
    """Prawdziwy plik ATT&CK; testy z nim są pomijane, gdy pliku nie pobrano."""
    settings = get_settings()
    path = bundle_path(settings.data_dir, settings.attack_version)
    if not path.is_file():
        pytest.skip(f"Brak {path.name}: uv run python -m app.attack.source")
    return load_knowledge_base(path, settings.attack_version)

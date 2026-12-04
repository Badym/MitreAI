from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RAG_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # .env całego projektu, potem rag/.env (ważniejszy); niezależnie od katalogu startu
        env_file=(RAG_ROOT.parent / ".env", RAG_ROOT / ".env"),
        env_prefix="RAG_",
        env_ignore_empty=True,
        extra="ignore",
    )

    app_name: str = "MitreAI RAG"

    # Wersja ATT&CK for ICS. Musi być w ATTACK_RELEASES (app/attack/source.py).
    attack_version: str = "20.1"
    data_dir: Path = RAG_ROOT / "data"

    # Model embeddingów. Rewizja przypięta, żeby wyniki nie zmieniły się po cichu,
    # gdy autorzy opublikują nową wersję modelu na Hugging Face.
    embedding_model: str = "BAAI/bge-m3"
    embedding_revision: str | None = "5617a9f61b028005a4858fdac845db406aefb181"
    embedding_device: str = "auto"  # auto = GPU, jeśli PyTorch je widzi, inaczej CPU
    embedding_max_seq_length: int = 512

    # Czy dokładać do dokumentów technik przykłady z prawdziwych ataków (app/search/documents.py)
    include_procedures: bool = True
    # Ile assetów brać pod uwagę dla opisu komponentu (app/search/service.py)
    asset_candidates: int = 3

    # Warstwa LLM (app/llm/). Bez klucza działa samo wyszukiwanie.
    gemini_api_key: SecretStr | None = None
    # Dostępne modele dla klucza: uv run python -m app.llm.gemini
    # 3.5-flash-lite: dostępny w darmowym progu (2026-12-02), odpowiada w ok. 1 s;
    # większe modele bywały przeciążone (503), a gemini-2.5-flash nie jest już dostępny.
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_s: float = 60.0
    # Ilu kandydatów z wyszukiwania dostaje LLM. 20, a nie 10, bo przy opisach objawów
    # właściwe techniki bywają na miejscach 9-14 (rag/README.md, znane ograniczenia).
    llm_candidates: int = 20
    # Krok 1 przed wyszukiwaniem: Gemini przeformułowuje opis (app/llm/prompt.py, EXPAND_*).
    # Drugie zapytanie do API na każdą wiadomość; false = jak w etapie 4.
    query_expansion: bool = True

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"


@lru_cache
def get_settings() -> Settings:
    return Settings()

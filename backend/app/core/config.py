from functools import lru_cache

from pydantic import EmailStr, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_ignore_empty=True,
        extra="ignore",
    )

    app_name: str = "MitreAI API"

    mongo_url: str = "mongodb://localhost:27017"
    mongo_db: str = "mitreai"
    mongo_timeout_ms: int = 5000

    jwt_secret: SecretStr = Field(min_length=32)
    jwt_expire_minutes: int = 60

    admin_email: EmailStr | None = None
    admin_password: SecretStr | None = None
    registration_enabled: bool = True

    available_models: list[str] = Field(default=["mock-small", "mock-large"], min_length=1)
    # Ile ostatnich wiadomości rozmowy (razem z nowym promptem) backend przekazuje dostawcy.
    # RagProvider wysyła z nich do Gemini najwyżej 6 wcześniejszych.
    llm_history_limit: int = Field(default=20, ge=1)

    # Serwis RAG (katalog rag/). Ustawiony: odpowiada RagProvider; pusty: atrapa MockProvider.
    rag_url: str | None = None
    rag_timeout_s: float = 120.0


@lru_cache
def get_settings() -> Settings:
    return Settings()

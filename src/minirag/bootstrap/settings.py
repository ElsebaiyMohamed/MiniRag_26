import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)
ENV_FILE = Path(__file__).resolve().parents[2] / ".env.app"

_DEPRECATED_APP_METADATA = ("APP_NAME", "APP_DESCRIPTION", "APP_VERSION")


def _secret_is_set(value: SecretStr | None) -> bool:
    return value is not None and bool(value.get_secret_value())


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    POSTGRES_USERNAME: str
    POSTGRES_PASSWORD: SecretStr
    POSTGRES_HOST: str
    POSTGRES_PORT: int
    POSTGRES_MAIN_DATABASE: str


class Settings(DatabaseSettings):
    FILE_ALLOWED_EXTENTIONS: list
    FILE_MAX_SIZE_IN_MB: int
    PAGE_WIDTH_MM: float = Field(default=210, gt=0, allow_inf_nan=False)
    PAGE_HEIGHT_MM: float = Field(default=297, gt=0, allow_inf_nan=False)
    PAGE_MARGIN_MM: float = Field(default=20, ge=0, allow_inf_nan=False)
    PAGE_CHARACTER_WIDTH_MM: float = Field(default=2.125, gt=0, allow_inf_nan=False)
    PAGE_LINE_HEIGHT_MM: float = Field(default=5.14, gt=0, allow_inf_nan=False)
    CSV_ROWS_PER_PAGE: int | None = Field(default=None, ge=1)
    XLSX_ROWS_PER_PAGE: int | None = Field(default=None, ge=1)
    CSV_ROWS_PER_DOC: int = Field(default=20, ge=1)
    CSV_MAX_ROWS: int = Field(default=100_000, ge=1)
    XLSX_ROWS_PER_DOC: int = Field(default=20, ge=1)
    XLSX_MAX_CELLS: int = Field(default=1_000_000, ge=1)
    XLSX_SKIP_HIDDEN_SHEETS: bool = True
    EPUB_MAX_CHARS: int = Field(default=5_000_000, ge=1)
    # Deprecated compatibility setting; default chunking is character-only.
    EMBED_MAX_TOKENS: int = Field(default=8192, ge=1)
    CHUNKER: Literal["default", "recursive"] = "default"
    AR_NORMALIZE: Literal["off", "basic", "aggressive"] = "off"

    FILE_DEAFAULT_CHUNK_SIZE: int
    PROCESSING_MAX_CONCURRENCY: int = Field(default=2, ge=1)
    EMBEDDING_BATCH_SIZE: int | None = Field(default=None, ge=1)
    INDEX_PAGE_SIZE: int = Field(default=500, ge=1)
    EMBEDDING_MAX_CONCURRENCY: int = Field(default=1, ge=1)
    EMBEDDING_MAX_RETRIES: int = Field(default=3, ge=0)
    EMBEDDING_RETRY_BASE_DELAY_SEC: float = Field(default=0.5, ge=0, allow_inf_nan=False)
    RETRIEVAL_MIN_SCORE: float | None = Field(default=None, allow_inf_nan=False)

    AUTH_ENABLED: bool = False
    API_KEYS: str = ""
    AUTH_HEADER: str = "X-API-Key"
    AUTH_PROTECT_DOCS: bool = True
    METRICS_TOKEN: SecretStr | None = None

    VECTORDB_BACKEND_LITERAL: list[str] | None = None
    VECTORDB_BACKEND: str = ""
    VECTOR_DB_DISTANCE_METRIC: str = "cosine"
    VECTOR_DB_PGVEC_INDEX_THRESHOLD: int

    OPENAI_API_KEY: SecretStr | None = None
    OPENAI_API_URL: str | None = None
    COHERE_API_KEY: SecretStr | None = None

    GENERATION_BACKEND: str
    EMBEDDING_BACKEND: str

    LLM_REQUEST_TIMEOUT_SEC: int = 60
    GENERATION_MODEL_ID: str | None = None
    EMBEDDING_MODEL_ID: str | None = None
    EMBEDDING_MODEL_SIZE: int | None = None

    INPUT_DEFAULT_MAX_CHAR: int = 2048
    DEAFAULT_MAX_OUTPUT_TOKENS: int = 2048
    GENERATION_DEFAULT_TEMPERATURE: float = 0.001

    PRIMARY_LANG: str = "en"
    DEFAULT_LANG: str = "en"

    @model_validator(mode="after")
    def _check_provider_keys(self):
        if min(self.PAGE_WIDTH_MM, self.PAGE_HEIGHT_MM) <= 2 * self.PAGE_MARGIN_MM:
            raise ValueError("Page dimensions must exceed twice PAGE_MARGIN_MM")
        hashes = [value.strip() for value in self.API_KEYS.split(",") if value.strip()]
        if any(not re.fullmatch(r"[0-9a-fA-F]{64}", value) for value in hashes):
            raise ValueError("API_KEYS must contain comma-separated SHA-256 hex digests")
        if self.AUTH_ENABLED and not hashes:
            raise ValueError("API_KEYS must contain at least one SHA-256 hash when AUTH_ENABLED=true")
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", self.AUTH_HEADER):
            raise ValueError("AUTH_HEADER must be a valid HTTP header name")
        backends = {self.GENERATION_BACKEND, self.EMBEDDING_BACKEND}
        if "OPENAI" in backends and not _secret_is_set(self.OPENAI_API_KEY):
            raise ValueError("OPENAI_API_KEY is required when a backend is OPENAI")
        if "COHERE" in backends and not _secret_is_set(self.COHERE_API_KEY):
            raise ValueError("COHERE_API_KEY is required when a backend is COHERE")
        return self

    @model_validator(mode="before")
    @classmethod
    def warn_deprecated_app_metadata(cls, values):
        if isinstance(values, dict):
            for key in _DEPRECATED_APP_METADATA:
                if key in values:
                    logger.warning(
                        "%s is deprecated and ignored. Use the metadata declared in pyproject.toml.",
                        key,
                    )
                    values.pop(key)
        return values


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()

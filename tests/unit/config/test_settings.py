import logging

import pytest
from pydantic import SecretStr, ValidationError

from minirag.bootstrap import settings as config
from minirag.bootstrap.settings import (
    DatabaseSettings,
    Settings,
    get_database_settings,
    get_settings,
)


@pytest.fixture
def settings_values():
    return {
        "POSTGRES_USERNAME": "test-user",
        "POSTGRES_PASSWORD": "test-password",
        "POSTGRES_HOST": "localhost",
        "POSTGRES_PORT": 5432,
        "POSTGRES_MAIN_DATABASE": "test-db",
        "FILE_ALLOWED_EXTENTIONS": ["text/plain", "text/markdown"],
        "FILE_MAX_SIZE_IN_MB": 10,
        "FILE_DEAFAULT_CHUNK_SIZE": 4096,
        "VECTOR_DB_PGVEC_INDEX_THRESHOLD": 1500,
        "GENERATION_BACKEND": "LOCAL",
        "EMBEDDING_BACKEND": "LOCAL",
        "OPENAI_API_KEY": "",
        "COHERE_API_KEY": "",
    }


def make_settings(settings_values, **overrides):
    return Settings(_env_file=None, **(settings_values | overrides))


def test_settings_load_required_values_and_preserve_declared_defaults(settings_values):
    settings = make_settings(settings_values)

    assert settings.POSTGRES_PASSWORD == SecretStr("test-password")
    assert settings.POSTGRES_PORT == 5432
    assert settings.FILE_ALLOWED_EXTENTIONS == ["text/plain", "text/markdown"]
    assert settings.CSV_ROWS_PER_DOC == 20
    assert settings.CSV_ROWS_PER_PAGE is None
    assert settings.XLSX_ROWS_PER_PAGE is None
    assert settings.PAGE_WIDTH_MM == 210
    assert settings.PAGE_HEIGHT_MM == 297
    assert settings.CSV_MAX_ROWS == 100_000
    assert settings.XLSX_ROWS_PER_DOC == 20
    assert settings.XLSX_MAX_CELLS == 1_000_000
    assert settings.XLSX_SKIP_HIDDEN_SHEETS is True
    assert settings.EPUB_MAX_CHARS == 5_000_000
    assert settings.EMBED_MAX_TOKENS == 8192
    assert settings.CHUNKER == "default"
    assert settings.AR_NORMALIZE == "off"
    assert settings.PROCESSING_MAX_CONCURRENCY == 2
    assert settings.EMBEDDING_BATCH_SIZE is None
    assert settings.INDEX_PAGE_SIZE == 500
    assert settings.EMBEDDING_MAX_CONCURRENCY == 1
    assert settings.EMBEDDING_MAX_RETRIES == 3
    assert settings.EMBEDDING_RETRY_BASE_DELAY_SEC == 0.5
    assert settings.RETRIEVAL_MIN_SCORE is None
    assert settings.AUTH_ENABLED is False
    assert settings.API_KEYS == ""
    assert settings.AUTH_HEADER == "X-API-Key"
    assert settings.AUTH_PROTECT_DOCS is True
    assert settings.METRICS_TOKEN is None
    assert settings.VECTORDB_BACKEND == ""
    assert settings.VECTOR_DB_DISTANCE_METRIC == "cosine"
    assert settings.LLM_REQUEST_TIMEOUT_SEC == 60
    assert settings.PRIMARY_LANG == "en"
    assert settings.DEFAULT_LANG == "en"
    assert settings.OPENAI_API_URL is None
    assert settings.GENERATION_MODEL_ID is None
    assert settings.EMBEDDING_MODEL_ID is None
    assert settings.EMBEDDING_MODEL_SIZE is None
    assert settings.INPUT_DEFAULT_MAX_CHAR == 2048
    assert settings.DEAFAULT_MAX_OUTPUT_TOKENS == 2048
    assert settings.GENERATION_DEFAULT_TEMPERATURE == 0.001


def test_settings_reject_missing_required_fields(settings_values):
    settings_values.pop("FILE_MAX_SIZE_IN_MB")

    with pytest.raises(ValidationError, match="FILE_MAX_SIZE_IN_MB"):
        make_settings(settings_values)


@pytest.mark.parametrize("field,value", [("CHUNKER", "unknown"), ("AR_NORMALIZE", "yes")])
def test_retrieval_settings_reject_unknown_values(settings_values, field, value):
    with pytest.raises(ValidationError):
        make_settings(settings_values, **{field: value})


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("CSV_ROWS_PER_DOC", 0),
        ("CSV_ROWS_PER_PAGE", 0),
        ("XLSX_ROWS_PER_PAGE", 0),
        ("PAGE_WIDTH_MM", 0),
        ("PAGE_CHARACTER_WIDTH_MM", 0),
        ("PAGE_LINE_HEIGHT_MM", 0),
        ("CSV_MAX_ROWS", 0),
        ("XLSX_ROWS_PER_DOC", 0),
        ("XLSX_MAX_CELLS", 0),
        ("EPUB_MAX_CHARS", 0),
        ("EMBED_MAX_TOKENS", 0),
        ("PROCESSING_MAX_CONCURRENCY", 0),
        ("EMBEDDING_BATCH_SIZE", 0),
        ("INDEX_PAGE_SIZE", 0),
        ("EMBEDDING_MAX_CONCURRENCY", 0),
        ("EMBEDDING_MAX_RETRIES", -1),
        ("EMBEDDING_RETRY_BASE_DELAY_SEC", -1),
        ("EMBEDDING_RETRY_BASE_DELAY_SEC", float("inf")),
        ("RETRIEVAL_MIN_SCORE", float("nan")),
        ("RETRIEVAL_MIN_SCORE", float("inf")),
    ],
)
def test_processing_limits_reject_invalid_values(settings_values, field, invalid_value):
    with pytest.raises(ValidationError):
        make_settings(settings_values, **{field: invalid_value})


def test_database_settings_loads_only_database_fields(settings_values):
    database_settings = DatabaseSettings(_env_file=None, **settings_values)

    assert database_settings.POSTGRES_USERNAME == "test-user"
    assert database_settings.POSTGRES_PASSWORD == SecretStr("test-password")
    assert database_settings.POSTGRES_HOST == "localhost"
    assert database_settings.POSTGRES_PORT == 5432
    assert database_settings.POSTGRES_MAIN_DATABASE == "test-db"
    assert not hasattr(database_settings, "FILE_MAX_SIZE_IN_MB")


@pytest.mark.parametrize("overrides", [
    {"PAGE_MARGIN_MM": 105}, {"PAGE_WIDTH_MM": float("nan")},
    {"PAGE_HEIGHT_MM": float("inf")}, {"PAGE_MARGIN_MM": -1},
])
def test_page_layout_rejects_invalid_dimensions(settings_values, overrides):
    with pytest.raises(ValidationError):
        make_settings(settings_values, **overrides)


def test_settings_load_from_env_file_and_environment_overrides_it(
    tmp_path, monkeypatch
):
    env_file = tmp_path / ".env.app"
    env_file.write_text(
        'POSTGRES_USERNAME="file-user"\nPOSTGRES_PASSWORD="file-password"\nPOSTGRES_HOST="file-host"\nPOSTGRES_PORT=5433\nPOSTGRES_MAIN_DATABASE="file-db"\nAPP_NAME="File app"\nAPP_DESCRIPTION="File description"\nFILE_ALLOWED_EXTENTIONS=["text/plain"]\nFILE_MAX_SIZE_IN_MB=5\nFILE_DEAFAULT_CHUNK_SIZE=2048\nVECTOR_DB_PGVEC_INDEX_THRESHOLD=1000\nGENERATION_BACKEND="LOCAL"\nEMBEDDING_BACKEND="LOCAL"\nOPENAI_API_KEY=""\nCOHERE_API_KEY=""',
        encoding="utf-8",
    )
    monkeypatch.setenv("POSTGRES_HOST", "env-host")

    settings = Settings(_env_file=env_file)

    assert settings.POSTGRES_HOST == "env-host"
    assert settings.POSTGRES_PORT == 5433


def test_database_settings_reads_the_same_configured_env_file(tmp_path):
    env_file = tmp_path / ".env.database"
    env_file.write_text(
        'POSTGRES_USERNAME="file-user"\nPOSTGRES_PASSWORD="file-password"\nPOSTGRES_HOST="db-host"\nPOSTGRES_PORT=5434\nPOSTGRES_MAIN_DATABASE="file-db"\nAPP_NAME="ignored extra setting"',
        encoding="utf-8",
    )

    settings = DatabaseSettings(_env_file=env_file)

    assert settings.POSTGRES_HOST == "db-host"
    assert settings.POSTGRES_PORT == 5434



@pytest.mark.parametrize("api_keys", ["plaintext", "abc", "g" * 64, "a" * 63])
def test_api_keys_reject_non_sha256_hex_digests(settings_values, api_keys):
    with pytest.raises(ValidationError, match="SHA-256 hex digests"):
        make_settings(settings_values, API_KEYS=api_keys)


def test_api_keys_accept_multiple_hashes_with_surrounding_whitespace(settings_values):
    first = "a" * 64
    second = "B" * 64

    settings = make_settings(settings_values, API_KEYS=f" {first}, ,{second} ")

    assert settings.API_KEYS == f" {first}, ,{second} "


def test_authentication_requires_at_least_one_api_key(settings_values):
    with pytest.raises(ValidationError, match="at least one SHA-256 hash"):
        make_settings(settings_values, AUTH_ENABLED=True)


def test_authentication_accepts_hashes_when_enabled(settings_values):
    settings = make_settings(settings_values, AUTH_ENABLED=True, API_KEYS="a" * 64)

    assert settings.AUTH_ENABLED is True


@pytest.mark.parametrize("header", ["invalid header", "bad:name", "", "two words"])
def test_auth_header_rejects_invalid_http_token_names(settings_values, header):
    with pytest.raises(ValidationError, match="valid HTTP header name"):
        make_settings(settings_values, AUTH_HEADER=header)


@pytest.mark.parametrize(
    "header",
    ["X-API-Key", "Authorization", "X_Custom.Token", "X!#$%&'*+.^_`|~09"],
)
def test_auth_header_accepts_valid_http_token_names(settings_values, header):
    assert make_settings(settings_values, AUTH_HEADER=header).AUTH_HEADER == header


@pytest.mark.parametrize(
    ("backend_field", "api_key_field", "backend"),
    [
        ("GENERATION_BACKEND", "OPENAI_API_KEY", "OPENAI"),
        ("EMBEDDING_BACKEND", "OPENAI_API_KEY", "OPENAI"),
        ("GENERATION_BACKEND", "COHERE_API_KEY", "COHERE"),
        ("EMBEDDING_BACKEND", "COHERE_API_KEY", "COHERE"),
    ],
)
def test_provider_backend_requires_its_api_key(
    settings_values, backend_field, api_key_field, backend
):
    with pytest.raises(ValidationError, match=f"{api_key_field} is required"):
        make_settings(settings_values, **{backend_field: backend})


@pytest.mark.parametrize(
    ("backend_field", "api_key_field", "backend"),
    [
        ("GENERATION_BACKEND", "OPENAI_API_KEY", "OPENAI"),
        ("EMBEDDING_BACKEND", "OPENAI_API_KEY", "OPENAI"),
        ("GENERATION_BACKEND", "COHERE_API_KEY", "COHERE"),
        ("EMBEDDING_BACKEND", "COHERE_API_KEY", "COHERE"),
    ],
)
def test_provider_backend_accepts_its_api_key(
    settings_values, backend_field, api_key_field, backend
):
    settings = make_settings(
        settings_values,
        **{backend_field: backend, api_key_field: "test-provider-key"},
    )

    assert getattr(settings, api_key_field) == SecretStr("test-provider-key")


@pytest.mark.parametrize("field,value", [
    ("APP_NAME", "Legacy Name"),
    ("APP_DESCRIPTION", "Legacy Description"),
    ("APP_VERSION", "9.9.9"),
])
def test_deprecated_app_metadata_is_ignored_with_warning(settings_values, caplog, field, value):
    caplog.set_level(logging.WARNING, logger="minirag.bootstrap.settings")

    settings = make_settings(settings_values, **{field: value})

    assert not hasattr(settings, field)
    assert f"{field} is deprecated and ignored" in caplog.text
    assert "pyproject.toml" in caplog.text


def test_get_settings_returns_cached_instance(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(config, "Settings", lambda: sentinel)
    get_settings.cache_clear()
    try:
        assert get_settings() is sentinel
        assert get_settings() is sentinel
    finally:
        get_settings.cache_clear()


def test_get_database_settings_returns_cached_instance(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(config, "DatabaseSettings", lambda: sentinel)
    get_database_settings.cache_clear()
    try:
        assert get_database_settings() is sentinel
        assert get_database_settings() is sentinel
    finally:
        get_database_settings.cache_clear()


def test_settings_accessors_can_be_cleared_to_reload_configuration(monkeypatch):
    instances = iter([object(), object()])
    monkeypatch.setattr(config, "Settings", lambda: next(instances))
    get_settings.cache_clear()
    try:
        first = get_settings()
        assert get_settings() is first

        get_settings.cache_clear()
        assert get_settings() is not first
    finally:
        get_settings.cache_clear()


def test_settings_and_database_settings_share_anchored_env_file_configuration():
    assert Settings.model_config["env_file"] == config.ENV_FILE
    assert DatabaseSettings.model_config["env_file"] == config.ENV_FILE
    assert Settings.model_config["env_file_encoding"] == "utf-8"
    assert Settings.model_config["case_sensitive"] is True
    assert Settings.model_config["extra"] == "ignore"

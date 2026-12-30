import tomllib
from pathlib import Path
from types import SimpleNamespace

from pydantic import SecretStr

from minirag.bootstrap.about import ABOUT
from minirag.bootstrap.settings import Settings
from minirag.main import create_app


def _make_settings(**overrides) -> Settings:
    values = {
        "POSTGRES_USERNAME": "u",
        "POSTGRES_PASSWORD": "super-secret-db-password",
        "POSTGRES_HOST": "localhost",
        "POSTGRES_PORT": 5432,
        "POSTGRES_MAIN_DATABASE": "db",
        "FILE_ALLOWED_EXTENTIONS": ["text/plain"],
        "FILE_MAX_SIZE_IN_MB": 5,
        "FILE_DEAFAULT_CHUNK_SIZE": 1024,
        "VECTOR_DB_PGVEC_INDEX_THRESHOLD": 100,
        "GENERATION_BACKEND": "OPENAI",
        "EMBEDDING_BACKEND": "OPENAI",
        "OPENAI_API_KEY": "super-secret-openai-key",
        "COHERE_API_KEY": "super-secret-cohere-key",
        "METRICS_TOKEN": "super-secret-metrics-token",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_about_reads_name_version_and_description_from_pyproject():
    pyproject = tomllib.loads(
        (Path(__file__).resolve().parents[3] / "pyproject.toml").read_text(encoding="utf-8")
    )
    project = pyproject["project"]
    assert (ABOUT.name, ABOUT.version, ABOUT.description) == (
        project["name"],
        project["version"],
        project["description"],
    )


def test_settings_redact_all_secret_fields():
    settings = _make_settings()
    rendered = repr(settings)
    assert isinstance(settings.POSTGRES_PASSWORD, SecretStr)
    assert isinstance(settings.OPENAI_API_KEY, SecretStr)
    assert isinstance(settings.COHERE_API_KEY, SecretStr)
    assert isinstance(settings.METRICS_TOKEN, SecretStr)
    assert "super-secret-db-password" not in rendered
    assert "super-secret-openai-key" not in rendered
    assert "super-secret-cohere-key" not in rendered
    assert "super-secret-metrics-token" not in rendered


def test_create_app_uses_about_metadata_and_accepts_explicit_settings():
    settings = SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        AUTH_PROTECT_DOCS=True,
        METRICS_TOKEN=None,
    )
    app = create_app(settings)  # type: ignore[arg-type]
    assert app.title == ABOUT.name
    assert app.version == ABOUT.version
    assert app.description == ABOUT.description

from io import StringIO
from pathlib import Path
from types import SimpleNamespace

from alembic import command
from alembic.config import Config

from minirag import helpers


def _migration_config(output_buffer):
    root = Path(__file__).resolve().parents[4]
    config_path = (
        root / "src/minirag/models/db_schemas/minirag26/alembic.ini.example"
    )
    return Config(str(config_path), output_buffer=output_buffer)


def test_offline_migrations_use_explicit_database_url():
    output = StringIO()
    config = _migration_config(output)
    config.set_main_option(
        "sqlalchemy.url",
        "postgresql+psycopg2://test:test@localhost/minirag_test",
    )

    command.upgrade(config, "4f840028cedb", sql=True)

    generated_sql = output.getvalue()
    assert "CREATE TABLE projects" in generated_sql
    assert "CREATE TABLE assets" in generated_sql
    assert "CREATE TABLE chunks" in generated_sql
    assert "alembic_version" in generated_sql


def test_offline_migrations_build_database_url_from_settings(monkeypatch):

    settings = SimpleNamespace(
        POSTGRES_USERNAME="test-user",
        POSTGRES_PASSWORD="test-password",
        POSTGRES_HOST="db.example.test",
        POSTGRES_PORT=5432,
        POSTGRES_MAIN_DATABASE="minirag_test",
    )
    settings_calls = []

    def get_settings():
        settings_calls.append(True)
        return settings

    monkeypatch.setattr(helpers, "get_database_settings", get_settings)

    output = StringIO()
    config = _migration_config(output)
    config.set_main_option("sqlalchemy.url", "driver://")

    command.upgrade(config, "4f840028cedb", sql=True)

    generated_sql = output.getvalue()
    assert "CREATE TABLE projects" in generated_sql
    assert settings_calls == [True]

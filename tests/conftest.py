import os
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))


ALEMBIC_CONFIG_PATH = os.path.join(
    os.path.dirname(__file__),
    "../src/models/db_schemas/minirag26/alembic.ini.example",
)


@pytest.fixture
def settings_stub(monkeypatch):
    from importlib import import_module

    base_controller = import_module("controllers.BaseController")
    monkeypatch.setattr(base_controller, "get_settings", lambda: SimpleNamespace())


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def pgvector_database():
    database_url = os.getenv("PGVECTOR_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set PGVECTOR_TEST_DATABASE_URL to run PostgreSQL integration tests")

    schema_name = f"test_{uuid4().hex}"
    admin_engine = create_async_engine(database_url)
    engine = None

    try:
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema_name}"'))

        # Alembic uses the synchronous psycopg2 driver. Pin its search_path to
        # the isolated schema while keeping the extension visible from public.
        migration_url = make_url(database_url).set(
            drivername="postgresql+psycopg2",
            query={"options": f"-csearch_path={schema_name},public"},
        )
        config = Config(ALEMBIC_CONFIG_PATH)
        config.set_main_option(
            "sqlalchemy.url",
            migration_url.render_as_string(hide_password=False).replace("%", "%%"),
        )
        command.upgrade(config, "head")

        engine = create_async_engine(
            database_url,
            poolclass=NullPool,
            connect_args={"server_settings": {"search_path": f"{schema_name},public"}},
        )
        yield {
            "engine": engine,
            "session_factory": async_sessionmaker(
                engine, class_=AsyncSession, expire_on_commit=False
            ),
            "schema_name": schema_name,
            "migration_config": config,
        }
    finally:
        if engine is not None:
            await engine.dispose()
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        await admin_engine.dispose()


@pytest_asyncio.fixture
async def pgvector_session_factory(pgvector_database):
    # Each test starts with empty application tables while reusing the migrated
    # session-scoped schema. CASCADE also handles dependent application tables.
    async with pgvector_database["engine"].begin() as connection:
        await connection.execute(
            text("TRUNCATE TABLE chunks, assets, projects RESTART IDENTITY CASCADE")
        )

    return pgvector_database["session_factory"]

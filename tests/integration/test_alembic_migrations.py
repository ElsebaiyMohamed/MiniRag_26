import pytest
from alembic import command
from sqlalchemy import inspect, text


def test_alembic_schema_has_no_model_drift(pgvector_database):
    command.check(pgvector_database["migration_config"])


@pytest.mark.asyncio
async def test_alembic_can_downgrade_to_base_and_upgrade_to_head(
    pgvector_database,
):
    config = pgvector_database["migration_config"]

    command.downgrade(config, "base")
    command.upgrade(config, "head")

    async with pgvector_database["engine"].connect() as connection:
        table_names = await connection.run_sync(
            lambda sync_connection: inspect(sync_connection).get_table_names()
        )
        current_revision = await connection.scalar(
            text("SELECT version_num FROM alembic_version")
        )

    assert {"projects", "assets", "chunks", "alembic_version"}.issubset(
        table_names
    )
    assert current_revision == "c31d7a9e5f42"

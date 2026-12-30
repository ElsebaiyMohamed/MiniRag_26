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


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("asset_names", "asset_statuses", "expected_message"),
    [
        (["duplicate.txt", "duplicate.txt"], [0, 1], "Duplicate asset names"),
        (["invalid-status.txt"], [99], "Invalid asset statuses"),
    ],
)
async def test_hardening_migration_preflight_rejects_invalid_existing_data(
    pgvector_database,
    asset_names,
    asset_statuses,
    expected_message,
):
    """The hardening migration must fail before applying schema changes."""
    from minirag.models.db_schemas import Asset, Project

    config = pgvector_database["migration_config"]
    project_id = 900001

    # Return to the schema state immediately before the hardening migration.
    command.downgrade(config, "4f840028cedb")

    try:
        async with pgvector_database["session_factory"]() as session:
            session.add(Project(project_id=project_id))
            session.add_all(
                [
                    Asset(
                        asset_project_id=project_id,
                        asset_type="file",
                        asset_name=name,
                        asset_size=1,
                        asset_status=status,
                    )
                    for name, status in zip(
                        asset_names, asset_statuses, strict=True
                    )
                ]
            )
            await session.commit()

        with pytest.raises(RuntimeError, match=expected_message):
            command.upgrade(config, "a68c4d91f203")

        async with pgvector_database["engine"].connect() as connection:
            current_revision = await connection.scalar(
                text("SELECT version_num FROM alembic_version")
            )

        assert current_revision == "4f840028cedb"
    finally:
        async with pgvector_database["engine"].begin() as connection:
            await connection.execute(
                text("DELETE FROM assets WHERE asset_project_id = :project_id"),
                {"project_id": project_id},
            )
            await connection.execute(
                text("DELETE FROM projects WHERE project_id = :project_id"),
                {"project_id": project_id},
            )

        command.upgrade(config, "head")

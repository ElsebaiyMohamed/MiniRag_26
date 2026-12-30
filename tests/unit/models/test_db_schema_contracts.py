from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint

from minirag.models.db_schemas import Asset, DataChunk, Project
from minirag.models.db_schemas.minirag26.schemas import SQLAlchemyBase


def test_all_application_models_are_registered_with_expected_tables():
    assert set(SQLAlchemyBase.metadata.tables) == {"projects", "assets", "chunks"}
    assert Asset.__tablename__ == "assets"
    assert Project.__tablename__ == "projects"
    assert DataChunk.__tablename__ == "chunks"


def test_asset_constraints_and_project_index_are_declared():
    table = Asset.__table__

    unique_constraints = {
        constraint.name: constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    check_constraints = {
        constraint.name: constraint
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert "uq_assets_project_asset_name" in unique_constraints
    assert tuple(
        column.name
        for column in unique_constraints["uq_assets_project_asset_name"].columns
    ) == ("asset_project_id", "asset_name")
    assert "ck_assets_asset_status" in check_constraints
    assert "asset_status IN (0, 1, 2)" in str(
        check_constraints["ck_assets_asset_status"].sqltext
    )
    assert "ix_asset_project_id" in {index.name for index in table.indexes}


def test_asset_and_chunk_foreign_keys_cascade_on_project_deletion():
    for table, column_name in (
        (Asset.__table__, "asset_project_id"),
        (DataChunk.__table__, "chunk_project_id"),
        (DataChunk.__table__, "chunk_asset_id"),
    ):
        foreign_key = next(
            constraint
            for constraint in table.constraints
            if isinstance(constraint, ForeignKeyConstraint)
            and column_name in {column.name for column in constraint.columns}
        )
        assert {element.ondelete for element in foreign_key.elements} == {"CASCADE"}


def test_chunk_indexes_cover_project_asset_and_asset_lookups():
    index_names = {index.name for index in DataChunk.__table__.indexes}

    assert index_names == {"ix_chunks_project_asset", "ix_chunk_asset_id"}


def test_project_relationships_use_delete_orphan_cascade():
    assert "delete-orphan" in Project.assets.property.cascade
    assert "delete-orphan" in Project.chunks.property.cascade
    assert "delete-orphan" in Asset.chunks.property.cascade

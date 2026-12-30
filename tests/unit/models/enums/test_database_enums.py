"""Contract tests for database collection names."""

from minirag.models.enums import DataBaseEnum


def test_database_collection_names_are_stable():
    assert {member.name: member.value for member in DataBaseEnum} == {
        "COLLECTION_PROJECT_NAME": "projects",
        "COLLECTION_CHUNK_NAME": "chunks",
        "COLLECTION_ASSET_NAME": "assets",
    }

"""Contract tests for asset type and lifecycle enums."""

from minirag.domain.projects.models import (
    AssetStatus,
    AssetType,
)


def test_asset_type_values_are_stable():
    assert {member.name: member.value for member in AssetType} == {
        "FILE": "file",
        "URL": "url",
    }


def test_asset_status_values_are_stable():
    assert {member.name: member.value for member in AssetStatus} == {
        "UPLOADED": 0,
        "CHUNKED": 1,
        "INDEXED": 2,
    }

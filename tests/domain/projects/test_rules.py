import pytest

from minirag.domain.projects import (
    AssetStatus,
    AssetType,
    InvalidAssetTransitionError,
    ProjectAssetSummary,
    ProjectStatusSnapshot,
    plan_indexing,
    plan_processing,
    snapshot_project_status,
)


def _asset(asset_id: int, status: AssetStatus) -> ProjectAssetSummary:
    return ProjectAssetSummary(asset_id=asset_id, asset_status=status.value)


def test_enum_values_match_existing_contract():
    assert AssetType.FILE == "file"
    assert AssetType.URL == "url"
    assert AssetStatus.UPLOADED == 0
    assert AssetStatus.CHUNKED == 1
    assert AssetStatus.INDEXED == 2


def test_invalid_asset_transition_error_message():
    err = InvalidAssetTransitionError(AssetStatus.INDEXED, AssetStatus.UPLOADED)
    assert err.current_status == 2
    assert err.target_status == 0
    assert "2 -> 0" in str(err)


def test_snapshot_project_status_counts():
    assets = [
        _asset(1, AssetStatus.UPLOADED),
        _asset(2, AssetStatus.CHUNKED),
        _asset(3, AssetStatus.CHUNKED),
        _asset(4, AssetStatus.INDEXED),
    ]
    snapshot = snapshot_project_status(assets)
    assert snapshot == ProjectStatusSnapshot(
        total_files=4,
        uploaded_files=1,
        chunked_files=2,
        indexed_files=1,
    )
    assert snapshot.to_dict() == {
        "total_files": 4,
        "uploaded_files": 1,
        "chunked_files": 2,
        "indexed_files": 1,
    }


@pytest.mark.parametrize(
    (
        "assets",
        "do_reset",
        "expected_outcome",
        "expected_reset",
        "expected_delete_chunks",
        "expected_selected",
    ),
    [
        ([], False, "no_files", (), False, ()),
        ([], True, "no_files", (), False, ()),
        (
            [_asset(1, AssetStatus.CHUNKED), _asset(2, AssetStatus.INDEXED)],
            False,
            "already_processed",
            (),
            False,
            (),
        ),
        (
            [
                _asset(1, AssetStatus.UPLOADED),
                _asset(2, AssetStatus.CHUNKED),
                _asset(3, AssetStatus.INDEXED),
            ],
            False,
            "ready",
            (),
            False,
            (1,),
        ),
        (
            [
                _asset(1, AssetStatus.UPLOADED),
                _asset(2, AssetStatus.CHUNKED),
                _asset(3, AssetStatus.INDEXED),
            ],
            True,
            "ready",
            (1, 2, 3),
            True,
            (1, 2, 3),
        ),
    ],
)
def test_plan_processing_matrix(
    assets,
    do_reset,
    expected_outcome,
    expected_reset,
    expected_delete_chunks,
    expected_selected,
):
    plan = plan_processing(assets, do_reset=do_reset)
    assert plan.outcome == expected_outcome
    assert plan.reset_asset_ids == expected_reset
    assert plan.delete_project_chunks is expected_delete_chunks
    assert plan.selected_asset_ids == expected_selected


@pytest.mark.parametrize(
    (
        "assets",
        "do_reset",
        "expected_outcome",
        "expected_reset",
        "expected_selected",
        "expected_create_collection",
    ),
    [
        ([], False, "no_files", (), (), False),
        ([], True, "no_files", (), (), False),
        (
            [_asset(1, AssetStatus.UPLOADED)],
            False,
            "needs_chunking",
            (),
            (),
            False,
        ),
        (
            [_asset(1, AssetStatus.UPLOADED)],
            True,
            "needs_chunking",
            (),
            (),
            True,
        ),
        (
            [_asset(1, AssetStatus.INDEXED)],
            False,
            "nothing_to_index",
            (),
            (),
            False,
        ),
        (
            [
                _asset(1, AssetStatus.UPLOADED),
                _asset(2, AssetStatus.CHUNKED),
                _asset(3, AssetStatus.INDEXED),
            ],
            False,
            "ready",
            (),
            (2,),
            True,
        ),
        (
            [
                _asset(1, AssetStatus.UPLOADED),
                _asset(2, AssetStatus.CHUNKED),
                _asset(3, AssetStatus.INDEXED),
            ],
            True,
            "ready",
            (3,),
            (2, 3),
            True,
        ),
    ],
)
def test_plan_indexing_matrix(
    assets,
    do_reset,
    expected_outcome,
    expected_reset,
    expected_selected,
    expected_create_collection,
):
    plan = plan_indexing(assets, do_reset=do_reset)
    assert plan.outcome == expected_outcome
    assert plan.reset_asset_ids == expected_reset
    assert plan.selected_asset_ids == expected_selected
    assert plan.should_create_collection is expected_create_collection
    assert plan.status_before_run == snapshot_project_status(assets)

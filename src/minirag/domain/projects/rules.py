from collections.abc import Sequence

from minirag.domain.projects.models import (
    AssetStatus,
    IndexingSelectionPlan,
    ProcessingSelectionPlan,
    ProjectAssetSummary,
    ProjectStatusSnapshot,
)


def snapshot_project_status(
    assets: Sequence[ProjectAssetSummary],
) -> ProjectStatusSnapshot:
    """Count project assets by lifecycle status before an operation runs."""
    return ProjectStatusSnapshot(
        total_files=len(assets),
        uploaded_files=sum(
            asset.asset_status == AssetStatus.UPLOADED for asset in assets
        ),
        chunked_files=sum(
            asset.asset_status == AssetStatus.CHUNKED for asset in assets
        ),
        indexed_files=sum(
            asset.asset_status == AssetStatus.INDEXED for asset in assets
        ),
    )


def plan_processing(
    assets: Sequence[ProjectAssetSummary],
    *,
    do_reset: bool,
) -> ProcessingSelectionPlan:
    """Determine which assets should be reset and processed."""
    if not assets:
        return ProcessingSelectionPlan(
            outcome="no_files",
            reset_asset_ids=(),
            delete_project_chunks=False,
            selected_asset_ids=(),
        )

    if do_reset:
        all_ids = tuple(asset.asset_id for asset in assets)
        return ProcessingSelectionPlan(
            outcome="ready",
            reset_asset_ids=all_ids,
            delete_project_chunks=True,
            selected_asset_ids=all_ids,
        )

    selected_ids = tuple(
        asset.asset_id
        for asset in assets
        if asset.asset_status == AssetStatus.UPLOADED
    )
    if not selected_ids:
        return ProcessingSelectionPlan(
            outcome="already_processed",
            reset_asset_ids=(),
            delete_project_chunks=False,
            selected_asset_ids=(),
        )

    return ProcessingSelectionPlan(
        outcome="ready",
        reset_asset_ids=(),
        delete_project_chunks=False,
        selected_asset_ids=selected_ids,
    )


def plan_indexing(
    assets: Sequence[ProjectAssetSummary],
    *,
    do_reset: bool,
) -> IndexingSelectionPlan:
    """Determine reset transitions, collection setup, and assets eligible for indexing."""
    status = snapshot_project_status(assets)
    if not assets:
        return IndexingSelectionPlan(
            outcome="no_files",
            status_before_run=status,
            reset_asset_ids=(),
            selected_asset_ids=(),
            should_create_collection=False,
        )

    if do_reset:
        reset_ids = tuple(
            asset.asset_id
            for asset in assets
            if asset.asset_status == AssetStatus.INDEXED
        )
        selected_ids = tuple(
            asset.asset_id
            for asset in assets
            if asset.asset_status in (AssetStatus.CHUNKED, AssetStatus.INDEXED)
        )
        outcome = (
            "ready"
            if selected_ids
            else ("needs_chunking" if status.uploaded_files > 0 else "nothing_to_index")
        )
        # Preserve existing behavior: reset creates/resets the collection even if
        # there are no eligible chunked/indexed assets to insert afterwards.
        return IndexingSelectionPlan(
            outcome=outcome,
            status_before_run=status,
            reset_asset_ids=reset_ids,
            selected_asset_ids=selected_ids,
            should_create_collection=True,
        )

    selected_ids = tuple(
        asset.asset_id
        for asset in assets
        if asset.asset_status == AssetStatus.CHUNKED
    )
    if not selected_ids:
        outcome = "needs_chunking" if status.uploaded_files > 0 else "nothing_to_index"
        return IndexingSelectionPlan(
            outcome=outcome,
            status_before_run=status,
            reset_asset_ids=(),
            selected_asset_ids=(),
            should_create_collection=False,
        )

    return IndexingSelectionPlan(
        outcome="ready",
        status_before_run=status,
        reset_asset_ids=(),
        selected_asset_ids=selected_ids,
        should_create_collection=True,
    )

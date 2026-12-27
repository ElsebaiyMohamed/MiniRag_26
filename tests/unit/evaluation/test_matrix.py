from argparse import Namespace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from eval.matrix import configurations, summarize
from eval.metrics import QueryMetrics
from eval.report import EvaluationQueryResult, build_report
from eval.run import parse_args, run_evaluation


def test_grid_covers_both_strategies_and_normalization_without_duplicates():
    grid = configurations(
        ["default", "recursive"], [400, 800], [0, 80], ["off", "basic"]
    )
    assert len(grid) == 16
    with pytest.raises(ValueError):
        configurations(["default"], [80], [80], ["off"])


def test_comparison_uses_matching_configuration_and_separate_languages():
    reports = []
    for strategy, values in [("default", (0.8, 0.6)), ("recursive", (0.7, 0.9))]:
        report = build_report(
            dataset="cars",
            model="local",
            embedding_tokens=0,
            embedding_cost=None,
            queries=[
                EvaluationQueryResult(
                    lang,
                    lang,
                    10,
                    False,
                    None,
                    QueryMetrics({1: value, 3: value, 5: value, 10: value}, value),
                )
                for lang, value in zip(("en", "ar"), values)
            ],
        )
        report["configuration"] = {
            "chunker": strategy,
            "chunk_size": 400,
            "overlap_size": 80,
            "ar_normalize": "off",
        }
        reports.append(report)
    rows = summarize(reports)
    assert rows[2]["delta_recall5"] == pytest.approx(-0.1)
    assert rows[3]["delta_recall5"] == pytest.approx(0.3)


@pytest.mark.parametrize(
    "flags",
    [
        ["--chunk-size", "0"],
        ["--overlap-size", "1000"],
        ["--limit", "5"],
        ["--k", "5,5"],
        ["--min-coverage", "0"],
    ],
)
def test_invalid_eval_parameters_fail_before_database_access(flags):
    with pytest.raises(SystemExit):
        parse_args(["--dataset", "unused", *flags])


@pytest.mark.asyncio
async def test_matrix_occupied_project_is_not_reset(monkeypatch, tmp_path):
    import eval.run as runner
    from eval.dataset import GoldSpan, RetrievalQuery

    (tmp_path / "corpus").mkdir()
    monkeypatch.setattr(
        runner,
        "load_dataset",
        lambda path: [RetrievalQuery("q", "en", "q", (GoldSpan("a", "b"),))],
    )
    monkeypatch.setattr(runner, "validate_corpus", lambda *args: "hash")
    monkeypatch.setattr(
        runner,
        "get_settings",
        lambda: SimpleNamespace(model_copy=lambda **kwargs: SimpleNamespace()),
    )
    container = SimpleNamespace(
        db_session_factory=object(),
        close=AsyncMock(),
        process_project=SimpleNamespace(execute=AsyncMock()),
    )
    monkeypatch.setattr(runner, "build_container", AsyncMock(return_value=container))
    monkeypatch.setattr(
        runner,
        "SqlAlchemyAssetRepository",
        lambda _: SimpleNamespace(
            get_project_assets=AsyncMock(
                return_value=[SimpleNamespace(asset_name="existing.md")]
            )
        ),
    )
    args = Namespace(
        dataset=str(tmp_path),
        config=None,
        chunker=None,
        ar_normalize=None,
        project_id=80000,
        require_empty_project=True,
    )
    with pytest.raises(ValueError, match="occupied"):
        await run_evaluation(args)
    container.process_project.execute.assert_not_awaited()
    container.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_matrix_writes_reports_and_retains_completed_runs_on_failure(
    monkeypatch, tmp_path
):
    import json

    from eval import matrix

    calls = []

    async def fake_run(args):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError("provider unavailable")
        report = build_report(
            dataset="cars",
            model="local",
            embedding_tokens=0,
            embedding_cost=None,
            queries=[
                EvaluationQueryResult(
                    lang,
                    lang,
                    1,
                    False,
                    None,
                    QueryMetrics({1: 1, 3: 1, 5: 1, 10: 1}, 1),
                )
                for lang in ("en", "ar")
            ],
        )
        report.update(
            configuration={
                "chunker": args.chunker,
                "chunk_size": args.chunk_size,
                "overlap_size": args.overlap_size,
                "ar_normalize": args.ar_normalize,
            },
            dataset_sha256="hash",
            processing={"seconds": 1, "chunks_added": 3},
            indexing={"seconds": 2},
        )
        return report

    monkeypatch.setattr(matrix, "run_evaluation", fake_run)
    args = Namespace(
        chunkers=["default", "recursive"],
        sizes=[400],
        overlaps=[0],
        normalizations=["off"],
        output_dir=str(tmp_path),
        project_start=90000,
        dataset="cars",
        config="local.env",
        page_size=10,
        min_coverage=0.5,
    )
    with pytest.raises(RuntimeError, match="provider unavailable"):
        await matrix.run_matrix(args)
    output = next(tmp_path.iterdir())
    assert (output / "run-001.json").is_file()
    assert (output / "comparison.md").is_file()
    assert (
        json.loads((output / "failure.json").read_text())["error_type"]
        == "RuntimeError"
    )
    assert [call.project_id for call in calls] == [90000, 90001]
    assert all(call.require_empty_project for call in calls)


@pytest.mark.asyncio
@pytest.mark.parametrize("exit_code", [0, 1])
async def test_isolated_worker_requires_empty_project_and_publishes_only_success(
    monkeypatch, tmp_path, exit_code
):
    import json
    from pathlib import Path

    from eval import matrix

    commands = []

    async def worker(*command):
        commands.append(command)
        if exit_code == 0:
            report = build_report(
                dataset="cars",
                model="embed",
                embedding_tokens=0,
                embedding_cost=None,
                queries=[
                    EvaluationQueryResult(
                        "q",
                        "en",
                        1,
                        False,
                        None,
                        QueryMetrics({1: 1, 3: 1, 5: 1, 10: 1}, 1),
                    )
                ],
            )
            report.update(
                configuration={
                    "chunker": "default",
                    "chunk_size": 400,
                    "overlap_size": 0,
                    "ar_normalize": "off",
                },
                dataset_sha256="hash",
                processing={"seconds": 1, "chunks_added": 1},
                indexing={"seconds": 2},
            )
            output = Path(command[command.index("--output-dir") + 1])
            output.mkdir(parents=True)
            (output / "report.json").write_text(json.dumps(report))
        return SimpleNamespace(wait=AsyncMock(return_value=exit_code))

    monkeypatch.setattr(matrix.asyncio, "create_subprocess_exec", worker)
    args = Namespace(
        chunkers=["default"],
        sizes=[400],
        overlaps=[0],
        normalizations=["off"],
        output_dir=str(tmp_path / "results"),
        project_start=9,
        dataset="cars",
        config="local.env",
        page_size=4,
        min_coverage=0.5,
        isolate_processes=True,
        publish_dir=tmp_path / "published",
    )
    if exit_code:
        with pytest.raises(RuntimeError, match="worker exited"):
            await matrix.run_matrix(args)
        assert not (tmp_path / "published").exists()
    else:
        await matrix.run_matrix(args)
        assert (tmp_path / "published/COMPARISON.md").exists()
    assert "--require-empty-project" in commands[0]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "processing_failure,indexing_failure",
    [(False, False), (True, False), (False, True)],
)
@pytest.mark.parametrize("existing", [False, True])
async def test_evaluation_wires_configuration_and_rejects_partial_ingestion(
    monkeypatch, tmp_path, processing_failure, indexing_failure, existing
):
    import json

    import eval.run as runner
    from helpers.config import Settings

    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus/car-en.md").write_text(
        "Check the battery under load.", encoding="utf-8"
    )
    (tmp_path / "queries.jsonl").write_text(
        json.dumps(
            {
                "id": "q",
                "lang": "en",
                "question": "What should be tested?",
                "gold": [
                    {"source": "car-en.md", "text": "Check the battery under load."}
                ],
            }
        ),
        encoding="utf-8",
    )
    settings = Settings.model_construct(
        CHUNKER="default",
        AR_NORMALIZE="off",
        EMBEDDING_MODEL_ID="local",
        EMBEDDING_MODEL_SIZE=3,
        EMBEDDING_BACKEND="OPENAI",
    )
    monkeypatch.setattr(runner, "get_settings", lambda: settings)
    container = SimpleNamespace(
        db_session_factory=object(),
        close=AsyncMock(),
        ingest_file=SimpleNamespace(
            execute=AsyncMock(return_value=SimpleNamespace(file_id="id_caren.md"))
        ),
        process_project=SimpleNamespace(
            process_asset=SimpleNamespace(
                loader_registry=object(), chunker_factory=object()
            ),
            execute=AsyncMock(
                return_value=SimpleNamespace(
                    outcome="processed",
                    no_files_success=0 if processing_failure else 1,
                    no_files_proceeds=1,
                    no_records_added=2,
                )
            ),
        ),
        index_project=SimpleNamespace(
            chunk_repository=object(),
            embedder=object(),
            vector_store=object(),
            execute=AsyncMock(
                return_value=SimpleNamespace(
                    outcome="success",
                    call_status={"file_failed": int(indexing_failure)},
                    embedding_tokens=10,
                )
            ),
        ),
        search_project=SimpleNamespace(
            vector_store=object(),
            execute=AsyncMock(
                return_value=SimpleNamespace(
                    outcome="success",
                    telemetry=SimpleNamespace(total_tokens=2, prompt_tokens=None),
                    documents=[
                        SimpleNamespace(
                            text="Check the battery under load.",
                            metadata={"source": "/uploads/id_caren.md"},
                        )
                    ],
                )
            ),
        ),
    )
    build = AsyncMock(return_value=container)
    monkeypatch.setattr(runner, "build_container", build)
    monkeypatch.setattr(
        runner,
        "SqlAlchemyAssetRepository",
        lambda _: SimpleNamespace(
            get_project_assets=AsyncMock(
                return_value=[SimpleNamespace(asset_name="id_caren.md")]
                if existing
                else []
            )
        ),
    )
    args = parse_args(
        [
            "--dataset",
            str(tmp_path),
            "--chunker",
            "recursive",
            "--ar-normalize",
            "basic",
            "--reset",
        ]
    )
    if processing_failure or indexing_failure:
        with pytest.raises(RuntimeError, match="incomplete"):
            await run_evaluation(args)
        container.search_project.execute.assert_not_awaited()
    else:
        report = await run_evaluation(args)
        assert report["configuration"]["chunker"] == "recursive"
        assert report["configuration"]["ar_normalize"] == "basic"
        assert report["metrics"]["en"]["recall_at"]["5"] == 1
        assert len(report["dataset_sha256"]) == 64
        assert (
            container.process_project.execute.call_args.args[0].chunker == "recursive"
        )
    assert settings.CHUNKER == "default" and settings.AR_NORMALIZE == "off"
    assert build.call_args.args[0].AR_NORMALIZE == "basic"
    assert container.ingest_file.execute.await_count == (0 if existing else 1)
    container.close.assert_awaited_once()

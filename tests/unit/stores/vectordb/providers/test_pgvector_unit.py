from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from minirag.stores.vectordb.providers.pg_vector import PgVector


class FakeSession:
    def __init__(self, execute=None):
        self.execute = execute or AsyncMock()
        self.commit = AsyncMock()
        self.rollback = AsyncMock()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    @asynccontextmanager
    async def begin(self):
        yield self


def make_store(session, *, distance="cosine", threshold=10):
    return PgVector(
        db_client=lambda: session,
        default_vector_size=3,
        distance_method=distance,
        index_threshold=threshold,
    )


@pytest.mark.unit
def test_constructor_configures_cosine_and_dot_operators():
    cosine = make_store(FakeSession(), distance="cosine")
    dot = make_store(FakeSession(), distance="dot")

    assert cosine.distance_method == "vector_cosine_ops"
    assert cosine.distance_operator == "<=>"
    assert cosine.score_template == "(1 - {d})"
    assert dot.distance_method == "vector_ip_ops"
    assert dot.distance_operator == "<#>"
    assert dot.score_template == "(-1 * {d})"


@pytest.mark.unit
def test_constructor_rejects_unsupported_distance_method():
    with pytest.raises(ValueError, match="Unsupported VECTOR_DB_DISTANCE_METRIC"):
        make_store(FakeSession(), distance="euclidean")


@pytest.mark.unit
def test_get_pg_collection_name_adds_prefix():
    store = make_store(FakeSession())

    assert store.get_pg_collection_name("documents") == "pgvector_documents"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_connect_creates_vector_extension_when_missing():
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    session = FakeSession(execute=AsyncMock(return_value=result))

    await make_store(session).connect()

    assert session.execute.await_count == 2
    assert "CREATE EXTENSION vector" in str(session.execute.await_args_list[1].args[0])
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_connect_does_not_create_existing_extension():
    result = MagicMock()
    result.scalar_one_or_none.return_value = 1
    session = FakeSession(execute=AsyncMock(return_value=result))

    await make_store(session).connect()

    session.execute.assert_awaited_once()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_connect_rolls_back_and_logs_extension_setup_failure(caplog):
    session = FakeSession(execute=AsyncMock(side_effect=RuntimeError("permission denied")))

    await make_store(session).connect()

    session.rollback.assert_awaited_once()
    assert "Vector extension setup" in caplog.text


@pytest.mark.asyncio
@pytest.mark.unit
async def test_disconnect_is_a_noop():
    await make_store(FakeSession()).disconnect()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_is_collection_existed_normalizes_name_and_returns_true():
    result = MagicMock()
    result.scalar_one_or_none.return_value = "pgvector_docs"
    session = FakeSession(execute=AsyncMock(return_value=result))

    exists = await make_store(session).is_collection_existed("docs")

    assert exists is True
    assert "pgvector_docs" in session.execute.await_args.args[1].values()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_list_all_collections_uses_escaped_prefix_pattern():
    result = MagicMock()
    result.scalars.return_value.all.return_value = ["pgvector_docs"]
    session = FakeSession(execute=AsyncMock(return_value=result))

    collections = await make_store(session).list_all_collections()

    assert collections == ["pgvector_docs"]
    assert session.execute.await_args.args[1] == {"prefix": r"pgvector\_%"}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_get_collection_info_returns_none_for_missing_table():
    result = MagicMock()
    result.fetchone.return_value = None
    session = FakeSession(execute=AsyncMock(return_value=result))

    assert await make_store(session).get_collection_info("missing") is None


@pytest.mark.asyncio
@pytest.mark.unit
async def test_get_collection_info_returns_table_metadata_and_record_count():
    table_result = MagicMock()
    table_result.fetchone.return_value = ("public", "pgvector_docs", "owner", None, True)
    count_result = MagicMock()
    count_result.scalar_one.return_value = 4
    session = FakeSession(execute=AsyncMock(side_effect=[table_result, count_result]))

    info = await make_store(session).get_collection_info("docs")

    assert info == {
        "table_info": {
            "schemaname": "public",
            "tablename": "pgvector_docs",
            "tableowner": "owner",
            "tablespace": None,
            "hasindexes": True,
        },
        "record_count": 4,
    }


@pytest.mark.asyncio
@pytest.mark.unit
async def test_delete_collection_drops_normalized_table_and_returns_true():
    session = FakeSession()

    assert await make_store(session).delete_collection("docs") is True
    assert "DROP TABLE IF EXISTS pgvector_docs" in str(session.execute.await_args.args[0])


@pytest.mark.asyncio
@pytest.mark.unit
async def test_delete_embeddings_by_asset_id_returns_affected_row_count():
    result = SimpleNamespace(rowcount=3)
    session = FakeSession(execute=AsyncMock(return_value=result))

    deleted = await make_store(session).delete_embeddings_by_asset_id("docs", 42)

    assert deleted == 3
    assert session.execute.await_args.args[1] == {"asset_id": 42}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_create_collection_creates_table_when_missing():
    exists_result = MagicMock()
    exists_result.scalar_one_or_none.return_value = None
    session = FakeSession(execute=AsyncMock(return_value=exists_result))
    store = make_store(session)
    store.is_collection_existed = AsyncMock(return_value=False)

    assert await store.create_collection("docs", embedding_size=3) is True
    assert "vector(3)" in str(session.execute.await_args.args[0])


@pytest.mark.asyncio
@pytest.mark.unit
async def test_create_collection_returns_false_when_table_creation_fails():
    session = FakeSession(execute=AsyncMock(side_effect=RuntimeError("DDL denied")))
    store = make_store(session)
    store.is_collection_existed = AsyncMock(return_value=False)

    assert await store.create_collection("docs", embedding_size=3) is False


@pytest.mark.asyncio
@pytest.mark.unit
async def test_create_collection_does_not_recreate_existing_table():
    session = FakeSession()
    store = make_store(session)
    store.is_collection_existed = AsyncMock(return_value=True)

    assert await store.create_collection("docs", embedding_size=3) is True
    session.execute.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_is_index_existed_returns_boolean():
    result = MagicMock()
    result.scalar_one_or_none.return_value = 1
    session = FakeSession(execute=AsyncMock(return_value=result))

    assert await make_store(session).is_index_existed("docs") is True


@pytest.mark.asyncio
@pytest.mark.unit
async def test_create_vector_index_skips_existing_index():
    session = FakeSession()
    store = make_store(session)
    store.is_index_existed = AsyncMock(return_value=True)

    assert await store.create_vector_index("docs") is False
    session.execute.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.unit
async def test_create_vector_index_skips_below_threshold():
    count_result = MagicMock()
    count_result.scalar_one.return_value = 9
    session = FakeSession(execute=AsyncMock(return_value=count_result))
    store = make_store(session, threshold=10)
    store.is_index_existed = AsyncMock(return_value=False)

    assert await store.create_vector_index("docs") is False
    assert session.execute.await_count == 1


@pytest.mark.asyncio
@pytest.mark.unit
async def test_create_vector_index_creates_index_at_threshold():
    count_result = MagicMock()
    count_result.scalar_one.return_value = 10
    session = FakeSession(execute=AsyncMock(return_value=count_result))
    store = make_store(session, threshold=10)
    store.is_index_existed = AsyncMock(return_value=False)

    assert await store.create_vector_index("docs") is True
    assert "USING hnsw" in str(session.execute.await_args.args[0])


@pytest.mark.asyncio
@pytest.mark.unit
async def test_reset_vector_index_drops_then_recreates_index():
    session = FakeSession()
    store = make_store(session)
    store.create_vector_index = AsyncMock(return_value=True)

    assert await store.reset_vector_index("docs") is True
    assert "DROP INDEX IF EXISTS pgvector_docs_vector_idx" in str(
        session.execute.await_args.args[0]
    )
    store.create_vector_index.assert_awaited_once_with(
        collection_name="pgvector_docs", index_type="hnsw"
    )


@pytest.mark.asyncio
@pytest.mark.unit
async def test_insert_one_rejects_missing_collection():
    store = make_store(FakeSession())
    store.is_collection_existed = AsyncMock(return_value=False)

    assert await store.insert_one("docs", "text", [1, 0], record_id=1, asset_id=2) is False


@pytest.mark.asyncio
@pytest.mark.unit
async def test_insert_one_rejects_missing_asset_or_record_id():
    store = make_store(FakeSession())
    store.is_collection_existed = AsyncMock(return_value=True)

    assert await store.insert_one("docs", "text", [1, 0], record_id=1) is False
    assert await store.insert_one("docs", "text", [1, 0], asset_id=2) is False


@pytest.mark.asyncio
@pytest.mark.unit
@pytest.mark.parametrize("metadata, expected", [(None, "{}"), ({"lang": "ar"}, '{"lang": "ar"}')])
async def test_insert_one_serializes_metadata_and_vector(metadata, expected):
    session = FakeSession()
    store = make_store(session)
    store.is_collection_existed = AsyncMock(return_value=True)
    store.create_vector_index = AsyncMock(return_value=False)

    assert await store.insert_one(
        "docs", "مرحبا", [1.0, 0.5], metadata=metadata, record_id=7, asset_id=8
    ) is True
    params = session.execute.await_args.args[1]
    assert params["vector"] == "[1.0,0.5]"
    assert params["metadata"] == expected
    assert params["chunk_id"] == 7
    assert params["asset_id"] == 8
    store.create_vector_index.assert_awaited_once_with(collection_name="pgvector_docs")


@pytest.mark.asyncio
@pytest.mark.unit
async def test_insert_many_rejects_missing_collection():
    store = make_store(FakeSession())
    store.is_collection_existed = AsyncMock(return_value=False)

    assert await store.insert_many("docs", ["a"], [[1]], record_ids=[1], asset_ids=[2]) == {
        "success": 0,
        "failed": 1,
    }


@pytest.mark.asyncio
@pytest.mark.unit
async def test_insert_many_rejects_mismatched_required_lists():
    store = make_store(FakeSession())
    store.is_collection_existed = AsyncMock(return_value=True)

    assert await store.insert_many(
        "docs", ["a", "b"], [[1], [2]], record_ids=[1], asset_ids=[2, 3]
    ) == {"success": 0, "failed": 2}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_insert_many_defaults_missing_metadata_and_counts_successes():
    session = FakeSession()
    store = make_store(session)
    store.is_collection_existed = AsyncMock(return_value=True)
    store.create_vector_index = AsyncMock(return_value=False)

    result = await store.insert_many(
        "docs", ["a", "b"], [[1, 0], [0, 1]], record_ids=[1, 2], asset_ids=[3, 4]
    )

    assert result == {"success": 2, "failed": 0}
    rows = session.execute.await_args.args[1]
    assert [row["metadata"] for row in rows] == ["{}", "{}"]
    store.create_vector_index.assert_awaited_once_with(collection_name="pgvector_docs")


@pytest.mark.asyncio
@pytest.mark.unit
async def test_insert_many_counts_failed_batch_and_continues():
    session = FakeSession(
        execute=AsyncMock(side_effect=[SQLAlchemyError("bad batch"), None])
    )
    store = make_store(session)
    store.is_collection_existed = AsyncMock(return_value=True)
    store.create_vector_index = AsyncMock(return_value=False)

    result = await store.insert_many(
        "docs",
        ["a", "b"],
        [[1], [2]],
        record_ids=[1, 2],
        asset_ids=[3, 4],
        batch_size=1,
    )

    assert result == {"success": 1, "failed": 1, "failed_chunk_ids": [1]}
    assert session.execute.await_count == 2


@pytest.mark.asyncio
@pytest.mark.unit
async def test_search_by_vector_returns_false_for_missing_collection():
    store = make_store(FakeSession())
    store.is_collection_existed = AsyncMock(return_value=False)

    assert await store.search_by_vector("docs", [1, 0], limit=5) is False


@pytest.mark.asyncio
@pytest.mark.unit
async def test_search_by_vector_maps_rows_to_retrieved_documents():
    result = MagicMock()
    result.fetchall.return_value = [
        SimpleNamespace(text="first", score=0.9, metadata={"source": "a"}),
        SimpleNamespace(text="second", score=0.5, metadata=None),
    ]
    session = FakeSession(execute=AsyncMock(return_value=result))
    store = make_store(session)
    store.is_collection_existed = AsyncMock(return_value=True)

    documents = await store.search_by_vector("docs", [1.0, 0.0], limit=2)

    assert [(doc.text, doc.score, doc.metadata) for doc in documents] == [
        ("first", 0.9, {"source": "a"}),
        ("second", 0.5, {}),
    ]
    statement = str(session.execute.await_args.args[0])
    assert "metadata AS metadata" in statement
    assert session.execute.await_args.args[1] == {"vector": "[1.0,0.0]", "limit": 2}


@pytest.mark.asyncio
@pytest.mark.unit
async def test_create_collection_resets_existing_collection_before_recreation():
    session = FakeSession()
    store = make_store(session)
    store.delete_collection = AsyncMock(return_value=True)
    store.is_collection_existed = AsyncMock(return_value=True)

    assert await store.create_collection("docs", embedding_size=3, do_reset=True) is True

    store.delete_collection.assert_awaited_once_with(collection_name="pgvector_docs")
    store.is_collection_existed.assert_awaited_once_with(
        collection_name="pgvector_docs"
    )
    session.execute.assert_not_awaited()

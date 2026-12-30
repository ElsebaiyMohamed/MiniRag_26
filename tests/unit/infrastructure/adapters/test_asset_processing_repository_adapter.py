from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from minirag.application.use_cases.ingestion.ports import NewChunk
from minirag.infrastructure.adapters.repositories import (
    SqlAlchemyAssetProcessingRepository,
)


class FakeSession:
    def __init__(self, rowcount=1):
        self.rowcount = rowcount
        self.added = []
        self.flushed = False

    @asynccontextmanager
    async def begin(self):
        yield

    async def execute(self, statement):
        self.statement = statement
        return SimpleNamespace(rowcount=self.rowcount)

    def add_all(self, records):
        self.added.extend(records)

    async def flush(self):
        self.flushed = True


@pytest.mark.asyncio
@pytest.mark.parametrize("chunks", [[], [
    NewChunk(
        project_id=1,
        asset_id=99,
        text="wrong asset",
        order=0,
        metadata={},
    )
]])
async def test_persist_rejects_empty_or_mismatched_chunks_without_opening_session(chunks):
    calls = []

    def session_factory():
        calls.append(True)
        raise AssertionError("A session must not be opened for invalid input")

    result = await SqlAlchemyAssetProcessingRepository(session_factory).persist(
        asset_id=10,
        chunks=chunks,
    )

    assert result == 0
    assert calls == []


@pytest.mark.asyncio
async def test_persist_returns_zero_when_asset_update_matches_no_rows():
    session = FakeSession(rowcount=0)

    @asynccontextmanager
    async def session_factory():
        yield session

    result = await SqlAlchemyAssetProcessingRepository(session_factory).persist(
        asset_id=10,
        chunks=[
            NewChunk(
                project_id=1,
                asset_id=10,
                text="chunk",
                order=0,
                metadata={},
            )
        ],
    )

    assert result == 0
    assert session.added == []
    assert session.flushed is False


@pytest.mark.asyncio
async def test_persist_adds_chunks_and_flushes_after_asset_transition():
    session = FakeSession(rowcount=1)

    @asynccontextmanager
    async def session_factory():
        yield session

    chunks = [
        NewChunk(
            project_id=1,
            asset_id=10,
            text="first",
            order=0,
            metadata={"source": "one.txt"},
        ),
        NewChunk(
            project_id=1,
            asset_id=10,
            text="second",
            order=1,
            metadata={"source": "one.txt"},
        ),
    ]

    result = await SqlAlchemyAssetProcessingRepository(session_factory).persist(
        asset_id=10,
        chunks=chunks,
    )

    assert result == 2
    assert [record.chunk_text for record in session.added] == ["first", "second"]
    assert [record.chunk_order for record in session.added] == [0, 1]
    assert session.flushed is True

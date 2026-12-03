from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

factory_module = import_module("stores.vectordb.VectorDBProviderFactory")
VectorDBProviderFactory = factory_module.VectorDBProviderFactory


@pytest.fixture
def factory_dependencies(monkeypatch):
    monkeypatch.setattr(factory_module, "BaseController", Mock(return_value=object()))


@pytest.mark.unit
def test_factory_creates_pgvector_with_configured_dependencies(monkeypatch, factory_dependencies):
    db_client = Mock(name="db_client")
    config = SimpleNamespace(
        VECTOR_DB_DISTANCE_METRIC="cosine",
        EMBEDDING_MODEL_SIZE=768,
        VECTOR_DB_PGVEC_INDEX_THRESHOLD=100,
    )
    provider = object()
    pgvector = Mock(return_value=provider)
    monkeypatch.setattr(factory_module, "PgVector", pgvector)

    result = VectorDBProviderFactory(config, db_client=db_client).create("PGVECTOR")

    assert result is provider
    pgvector.assert_called_once_with(
        db_client=db_client,
        distance_method="cosine",
        default_vector_size=768,
        index_threshold=100,
    )


@pytest.mark.unit
def test_factory_rejects_unsupported_provider(factory_dependencies):
    config = SimpleNamespace(
        VECTOR_DB_DISTANCE_METRIC="cosine",
        EMBEDDING_MODEL_SIZE=3,
        VECTOR_DB_PGVEC_INDEX_THRESHOLD=10,
    )

    with pytest.raises(ValueError, match="Unsupported VectorDB provider"):
        VectorDBProviderFactory(config).create("UNKNOWN")

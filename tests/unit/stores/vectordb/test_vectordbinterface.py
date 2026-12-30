import inspect

import pytest

from minirag.stores.vectordb.vectordb_interface import VectorDBInterface


@pytest.mark.unit
def test_vector_db_interface_declares_all_provider_operations():
    expected_methods = {
        "connect",
        "disconnect",
        "is_collection_existed",
        "list_all_collections",
        "get_collection_info",
        "delete_collection",
        "create_collection",
        "insert_one",
        "insert_many",
        "search_by_vector",
        "delete_embeddings_by_asset_id",
    }

    assert expected_methods <= set(VectorDBInterface.__abstractmethods__)
    assert inspect.isabstract(VectorDBInterface)


@pytest.mark.unit
def test_incomplete_provider_cannot_be_instantiated():
    class IncompleteProvider(VectorDBInterface):
        pass

    with pytest.raises(TypeError, match="abstract"):
        IncompleteProvider()

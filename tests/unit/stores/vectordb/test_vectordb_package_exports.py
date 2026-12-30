from importlib import import_module

import pytest

from minirag.stores import vectordb
from minirag.stores.vectordb import providers


@pytest.mark.parametrize(
    ("package", "attribute", "module_path"),
    [
        (
            vectordb,
            "VectorDBProviderFactory",
            "minirag.stores.vectordb.vectordb_provider_factory",
        ),
        (providers, "PgVector", "minirag.stores.vectordb.providers.pg_vector"),
    ],
)
def test_vectordb_packages_reexport_public_classes(
    package, attribute, module_path
):
    implementation = import_module(module_path)

    assert getattr(package, attribute) is getattr(implementation, attribute)

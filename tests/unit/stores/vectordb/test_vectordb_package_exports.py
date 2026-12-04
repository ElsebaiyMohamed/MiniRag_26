from importlib import import_module

import pytest

from stores import vectordb
from stores.vectordb import providers


@pytest.mark.parametrize(
    ("package", "attribute", "module_path"),
    [
        (
            vectordb,
            "VectorDBProviderFactory",
            "stores.vectordb.VectorDBProviderFactory",
        ),
        (providers, "PgVector", "stores.vectordb.providers.PgVector"),
    ],
)
def test_vectordb_packages_reexport_public_classes(
    package, attribute, module_path
):
    implementation = import_module(module_path)

    assert getattr(package, attribute) is getattr(implementation, attribute)

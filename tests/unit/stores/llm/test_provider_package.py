from types import SimpleNamespace

import pytest

from minirag.stores.llm import providers


def test_provider_package_declares_lazy_public_exports():
    assert providers.__all__ == ["CohereProvider", "OpenAiProvider"]


@pytest.mark.parametrize(
    ("attribute", "module_path", "class_name"),
    [
        ("CohereProvider", ".cohere_provider", "CohereProvider"),
        ("OpenAiProvider", ".openai_provider", "OpenAiProvider"),
    ],
)
def test_provider_package_resolves_exports_lazily(
    monkeypatch, attribute, module_path, class_name
):
    sentinel = object()
    calls = []

    def fake_import_module(requested_module, package):
        calls.append((requested_module, package))
        return SimpleNamespace(**{class_name: sentinel})

    # Importing a provider submodule binds it to the parent package under the
    # same attribute name. Remove that cached binding so this test exercises
    # the package's lazy __getattr__ path regardless of test execution order.
    cached_export = providers.__dict__.pop(attribute, None)
    monkeypatch.setattr(providers, "import_module", fake_import_module)
    try:
        assert getattr(providers, attribute) is sentinel
        assert calls == [(module_path, "minirag.stores.llm.providers")]
    finally:
        if cached_export is not None:
            setattr(providers, attribute, cached_export)


def test_provider_package_rejects_unknown_attributes():
    with pytest.raises(AttributeError, match="UnknownProvider"):
        _ = providers.UnknownProvider

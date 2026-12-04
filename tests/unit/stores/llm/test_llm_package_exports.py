from importlib import import_module

import pytest

from stores import llm
from stores.llm import templates


@pytest.mark.parametrize(
    ("package", "attribute", "module_path"),
    [
        (llm, "LLMProviderFactory", "stores.llm.LLMProviderFactory"),
        (templates, "TemplateParser", "stores.llm.templates.template_parser"),
    ],
)
def test_llm_packages_reexport_public_classes(package, attribute, module_path):
    implementation = import_module(module_path)

    assert getattr(package, attribute) is getattr(implementation, attribute)

import re
import tomllib
from pathlib import Path

from minirag.bootstrap.about import ABOUT

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)


def test_about_matches_pyproject() -> None:
    project = PYPROJECT["project"]
    assert (ABOUT.name, ABOUT.version, ABOUT.description) == (
        project["name"],
        project["version"],
        project["description"],
    ), "installed metadata is stale: run `uv sync`"


def test_version_is_semver() -> None:
    assert SEMVER.fullmatch(PYPROJECT["project"]["version"])


def test_changelog_has_version_section_and_single_unreleased() -> None:
    changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{ABOUT.version}]" in changelog, (
        f"add a docs/CHANGELOG.md section for version {ABOUT.version}"
    )
    unreleased_headings = re.findall(r"^## \[Unreleased\]\s*$", changelog, flags=re.MULTILINE)
    assert len(unreleased_headings) == 1, (
        "docs/CHANGELOG.md must contain exactly one '## [Unreleased]' heading"
    )

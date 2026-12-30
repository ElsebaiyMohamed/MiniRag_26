"""Service name, version, and description read from installed package metadata.

pyproject.toml ([project] name, version, description) is the single source of
truth for application identity and versioning.
"""

from dataclasses import dataclass
from importlib.metadata import metadata

DISTRIBUTION = "minirag"


@dataclass(frozen=True)
class About:
    name: str
    version: str
    description: str


def _read() -> About:
    meta = metadata(DISTRIBUTION)
    return About(
        name=meta["Name"],
        version=meta["Version"],
        description=meta["Summary"],
    )


ABOUT = _read()

"""Compatibility re-export; canonical settings live in minirag.bootstrap.settings."""

from minirag.bootstrap.settings import (
    ENV_FILE,
    DatabaseSettings,
    Settings,
    get_database_settings,
    get_settings,
)

__all__ = [
    "ENV_FILE",
    "DatabaseSettings",
    "Settings",
    "get_database_settings",
    "get_settings",
]

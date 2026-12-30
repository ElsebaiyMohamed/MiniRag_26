"""API-key authentication dependencies and verification helpers."""

import hashlib
import hmac
import logging
import re

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader

from minirag.helpers import Settings, get_settings

logger = logging.getLogger(__name__)
_BEARER_PATTERN = re.compile(r"^Bearer\s+(.+)$", re.IGNORECASE)
api_key_header = APIKeyHeader(
    name="X-API-Key",
    scheme_name="ApiKeyAuth",
    auto_error=False,
)

def configured_api_key_hashes(settings: Settings) -> tuple[str, ...]:
    """Return normalized configured SHA-256 hashes without exposing key material."""
    return tuple(
        value.strip().lower()
        for value in settings.API_KEYS.split(",")
        if value.strip()
    )


def _presented_keys(request: Request, header_name: str) -> tuple[str, ...]:
    candidates: list[str] = []
    custom_value = request.headers.get(header_name)
    if custom_value:
        if header_name.lower() == "authorization":
            match = _BEARER_PATTERN.fullmatch(custom_value.strip())
            if match:
                candidates.append(match.group(1))
        else:
            candidates.append(custom_value.strip())

    authorization = request.headers.get("Authorization", "")
    match = _BEARER_PATTERN.fullmatch(authorization.strip())
    if match and match.group(1) not in candidates:
        candidates.append(match.group(1))
    return tuple(candidate for candidate in candidates if candidate)


def _matching_api_key_index(candidate: str, hashes: tuple[str, ...]) -> int | None:
    candidate_hash = hashlib.sha256(candidate.encode("utf-8")).hexdigest()
    matched_index = None
    # Compare every configured hash; never log the presented key or its digest.
    for index, expected_hash in enumerate(hashes, start=1):
        if hmac.compare_digest(candidate_hash, expected_hash):
            matched_index = index
    return matched_index


async def authenticate_request(
    request: Request,
    settings: Settings,
    *,
    allow_metrics_token: bool = False,
) -> None:
    """Enforce API-key auth, optionally allowing the dedicated metrics token."""
    if not settings.AUTH_ENABLED:
        return

    hashes = configured_api_key_hashes(settings)
    for candidate in _presented_keys(request, settings.AUTH_HEADER):
        key_index = _matching_api_key_index(candidate, hashes)
        if key_index is not None:
            logger.info("API authentication succeeded with key#%d", key_index)
            return

        metrics_token = (
            settings.METRICS_TOKEN.get_secret_value()
            if settings.METRICS_TOKEN is not None
            else None
        )
        if (
            allow_metrics_token
            and metrics_token
            and hmac.compare_digest(candidate, metrics_token)
        ):
            logger.info("Metrics authentication succeeded with METRICS_TOKEN")
            return

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"signal": "UNAUTHORIZED"},
        headers={"WWW-Authenticate": "Bearer"},
    )


async def require_api_key(
    request: Request,
    api_key: str | None = Depends(api_key_header),
    settings: Settings = Depends(get_settings),
) -> None:
    await authenticate_request(request, settings)


async def require_metrics_access(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    await authenticate_request(
        request,
        settings,
        allow_metrics_token=True,
    )

from fastapi import APIRouter, Depends

from minirag.api.auth import require_api_key
from minirag.api.deps import get_available_formats_use_case
from minirag.application.use_cases.get_available_formats import GetAvailableFormats
from minirag.__version__ import __version__
from minirag.helpers import Settings, get_settings

base_router = APIRouter(tags=["v1"], dependencies=[Depends(require_api_key)])


@base_router.get("/")
async def read_root(app_settings: Settings = Depends(get_settings)):
    return {
        "app_name": app_settings.APP_NAME,
        "version": __version__,
        "description": app_settings.APP_DESCRIPTION,
    }


@base_router.get("/version")
async def read_version():
    return {
        "version": __version__,
    }

@base_router.get("/formats")
async def read_formats(
    use_case: GetAvailableFormats = Depends(
        get_available_formats_use_case
    ),
):
    result = use_case.execute()

    return {
        "supported": result.supported,
        "disabled": [
            {
                "extension": item.extension,
                "reason": item.reason,
            }
            for item in result.disabled
        ],
        "not_implemented": result.not_implemented,
    }
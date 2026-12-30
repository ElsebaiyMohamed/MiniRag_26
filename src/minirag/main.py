import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from minirag.api.auth import authenticate_request
from minirag.api.handlers import install_exception_handlers
from minirag.bootstrap.about import ABOUT
from minirag.bootstrap.container import build_container
from minirag.bootstrap.settings import Settings, get_settings
from minirag.routes import base, data, nlp
from minirag.utils.metrics import setup_metrics

logger = logging.getLogger(__name__)
_DOCS_PATHS = {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application with an explicit or environment-loaded Settings."""

    @asynccontextmanager
    async def app_lifespan(app: FastAPI):
        active_settings = settings or get_settings()
        logger.info("Starting %s version %s", ABOUT.name, ABOUT.version)
        if not active_settings.AUTH_ENABLED:
            logger.warning("Authentication is DISABLED; every endpoint is public")
        container = await build_container(active_settings)
        app.state.container = container
        try:
            # Starlette exposes lifespan state as request.state for each request.
            yield {"container": container}
        finally:
            try:
                await container.close()
            finally:
                app.state.container = None

    application = FastAPI(
        title=ABOUT.name,
        version=ABOUT.version,
        description=ABOUT.description,
        lifespan=app_lifespan,
    )

    if settings is not None:
        application.dependency_overrides[get_settings] = lambda: settings

    @application.middleware("http")
    async def protect_documentation(request: Request, call_next):
        active_settings = settings or get_settings()
        if (
            request.url.path in _DOCS_PATHS
            and active_settings.AUTH_ENABLED
            and active_settings.AUTH_PROTECT_DOCS
        ):
            try:
                await authenticate_request(request, active_settings)
            except HTTPException as error:
                return JSONResponse(
                    status_code=error.status_code,
                    content={"detail": error.detail},
                    headers=error.headers,
                )
        return await call_next(request)

    @application.get("/health", include_in_schema=False)
    async def health():
        return {"status": "ok"}

    install_exception_handlers(application)
    setup_metrics(application)

    application.include_router(base.base_router)
    application.include_router(data.data_router)
    application.include_router(nlp.nlp_router)
    return application


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Module-level lifespan helper retained for compatibility with direct FastAPI tests."""
    logger.info("Starting %s version %s", ABOUT.name, ABOUT.version)
    settings = get_settings()
    if not settings.AUTH_ENABLED:
        logger.warning("Authentication is DISABLED; every endpoint is public")
    container = await build_container()
    app.state.container = container
    try:
        yield {"container": container}
    finally:
        try:
            await container.close()
        finally:
            app.state.container = None


app = create_app()

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from minirag.__version__ import __version__
from minirag.api.auth import authenticate_request
from minirag.api.handlers import install_exception_handlers
from minirag.bootstrap.container import build_container
from minirag.helpers import get_settings
from minirag.routes import base, data, nlp
from minirag.utils.metrics import setup_metrics

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting MiniRag_26 version %s", __version__)
    settings = get_settings()
    if not settings.AUTH_ENABLED:
        logger.warning("Authentication is DISABLED; every endpoint is public")
    container = await build_container()
    app.state.container = container
    try:
        # Starlette exposes lifespan state as request.state for each request.
        yield {"container": container}
    finally:
        try:
            await container.close()
        finally:
            app.state.container = None


app = FastAPI(
    title="MiniRag_26",
    version=__version__,
    description="Question Answering System",
    lifespan=lifespan,
)

_DOCS_PATHS = {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}


@app.middleware("http")
async def protect_documentation(request: Request, call_next):
    settings = get_settings()
    if (
        request.url.path in _DOCS_PATHS
        and settings.AUTH_ENABLED
        and settings.AUTH_PROTECT_DOCS
    ):
        try:
            await authenticate_request(request, settings)
        except HTTPException as error:
            return JSONResponse(
                status_code=error.status_code,
                content={"detail": error.detail},
                headers=error.headers,
            )
    return await call_next(request)


@app.get("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}


install_exception_handlers(app)
setup_metrics(app)

app.include_router(base.base_router)
app.include_router(data.data_router)
app.include_router(nlp.nlp_router)

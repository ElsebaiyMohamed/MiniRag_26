import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from __version__ import __version__
from api.handlers import install_exception_handlers
from bootstrap.container import build_container
from routes import base, data, nlp
from utils.metrics import setup_metrics

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting MiniRag_26 version %s", __version__)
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

install_exception_handlers(app)
setup_metrics(app)

app.include_router(base.base_router)
app.include_router(data.data_router)
app.include_router(nlp.nlp_router)

import logging
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from middleware.auth import TokenAuthMiddleware
from routes import batches, health, root
from services.job_runner import JobRunner
from services.job_store import JobStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("%s %s starting", settings.APP_NAME, settings.APP_VERSION)
    store = JobStore(
        settings.DATA_DIR / "jobs.db", settings.JOB_STALE_SECONDS, settings.JOB_MAX_ATTEMPTS
    )
    app.state.job_store = store
    app.state.job_runner = JobRunner(settings.DATA_DIR, store, timeout=settings.JOB_TIMEOUT_SECONDS)
    app.state.job_runner.start()
    yield
    app.state.job_runner.stop()
    logger.info("shutting down")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=settings.APP_DESCRIPTION,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TokenAuthMiddleware)

app.include_router(root.router)
app.include_router(health.router)
app.include_router(batches.router)


if __name__ == "__main__":
    uvicorn.run(
        "app:app",
        host=settings.SERVER_HOST,
        port=settings.SERVER_PORT,
        log_level="info",
        workers=settings.WORKERS,
    )

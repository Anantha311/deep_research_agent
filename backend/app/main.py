"""FastAPI entry point. Run from backend/ with: uvicorn app.main:app --reload"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes import router
from app.core.config import settings
from app.db.engine import close_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for noisy in ("httpx", "google_genai"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if missing := settings.missing():
        logger.warning("Missing settings: %s", ", ".join(missing))
    yield
    await close_engine()


async def database_error(request: Request, error: Exception) -> JSONResponse:
    logger.error("Database error on %s %s", request.method, request.url.path, exc_info=error)
    detail = "The database isn't available. Check DATABASE_URL and run `alembic upgrade head`."
    return JSONResponse({"detail": detail}, status_code=503)


def create_app() -> FastAPI:
    app = FastAPI(title="Deep Research Agent", lifespan=lifespan)
    app.add_exception_handler(SQLAlchemyError, database_error)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Content-Type"],
        )

    app.include_router(router)

    # After `npm run build`, the API also serves the React app.
    if settings.frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="frontend")

    return app


app = create_app()

"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.error_responses import register_error_handler
from app.core.config import AppSettings, load_settings
from app.core.logging_setup import configure_logging


def create_app(*, settings: AppSettings) -> FastAPI:
    """Build the application: logging, error handling and routes."""
    configure_logging(settings=settings)
    application = FastAPI(title="OpenScore AI", version="0.1.0")
    register_error_handler(app=application)
    application.add_api_route(path="/api/health", endpoint=health, methods=["GET"])
    return application


def health() -> dict[str, str]:
    """Liveness check used by the frontend and deployment tooling."""
    return {"status": "ok"}


app = create_app(settings=load_settings())

"""FastAPI application entry point."""

from fastapi import FastAPI

app = FastAPI(title="OpenScore AI", version="0.1.0")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness check used by the frontend and deployment tooling."""
    return {"status": "ok"}

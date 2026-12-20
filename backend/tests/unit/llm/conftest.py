import pytest


@pytest.fixture
def anyio_backend() -> str:
    # The backend runs on asyncio (uvicorn), so async tests do too.
    return "asyncio"

"""The route that says what an upload can ask for."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict


class UploadOptionsResponse(BaseModel):
    """What this installation offers when a piece is uploaded."""

    model_config = ConfigDict(frozen=True)

    offers_overnight_reading: bool


def create_upload_options_router(*, offers_overnight_reading: bool) -> APIRouter:
    """Build the route."""
    router = APIRouter(tags=["jobs"])

    def get_upload_options() -> UploadOptionsResponse:
        """What the upload form can offer."""
        return UploadOptionsResponse(offers_overnight_reading=offers_overnight_reading)

    router.add_api_route(
        path="/api/v1/upload-options",
        endpoint=get_upload_options,
        methods=["GET"],
        response_model=UploadOptionsResponse,
    )
    return router

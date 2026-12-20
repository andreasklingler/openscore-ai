"""Errors the exporters report to the user."""

from http import HTTPStatus
from typing import ClassVar

from app.domain.errors import ErrorCode, OpenScoreError


class UnsupportedScoreForExportError(OpenScoreError):
    """The score uses something the exporters cannot write yet, e.g. a second staff in a part."""

    error_code: ClassVar[ErrorCode] = ErrorCode.UNSUPPORTED_SCORE_FOR_EXPORT
    http_status: ClassVar[HTTPStatus] = HTTPStatus.UNPROCESSABLE_ENTITY

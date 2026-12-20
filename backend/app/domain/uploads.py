"""Errors for uploaded files that cannot become a job."""

from http import HTTPStatus
from typing import ClassVar

from app.domain.errors import ErrorCode, OpenScoreError


class InvalidUploadError(OpenScoreError):
    """The uploaded file is too large, has too many pages or is not a PDF."""

    error_code: ClassVar[ErrorCode] = ErrorCode.INVALID_UPLOAD
    http_status: ClassVar[HTTPStatus] = HTTPStatus.UNPROCESSABLE_ENTITY


class PdfUnreadableError(InvalidUploadError):
    """The file cannot be opened as a PDF, or the PDF has no pages.

    At upload this rejects the file. In the worker it fails the job with `pdf_unreadable`.
    """

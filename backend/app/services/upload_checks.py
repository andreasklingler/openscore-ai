"""The checks every uploaded PDF passes before it is stored: a job's sheet or a part sheet."""

from app.core.config import BYTES_PER_MEGABYTE, AppSettings
from app.domain.jobs.uploads import InvalidUploadError
from app.services.page_preparation import count_pdf_pages


def check_uploaded_pdf(*, content: bytes, settings: AppSettings) -> None:
    """Check size, that the file is a PDF, and its page count and page sizes.

    Args:
        content: The file's bytes, at most one byte more than the upload limit.
        settings: The upload limits.

    Raises:
        InvalidUploadError: The file is too large, has too many pages or is not a PDF.
    """
    if len(content) > settings.max_upload_bytes:
        max_megabytes = settings.max_upload_bytes // BYTES_PER_MEGABYTE
        message = f"The file is larger than {max_megabytes} MB."
        raise InvalidUploadError(message=message)
    page_count = count_pdf_pages(pdf_bytes=content, settings=settings)
    max_upload_pages = settings.max_upload_pages
    if page_count > max_upload_pages:
        message = f"The PDF has {page_count} pages; at most {max_upload_pages} are allowed."
        raise InvalidUploadError(message=message)

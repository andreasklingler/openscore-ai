"""The checks every uploaded PDF passes before it is stored: a job's sheet or a part sheet."""

from app.core.config import (
    BYTES_PER_MEGABYTE,
    AppSettings,
)
from app.domain.jobs.job import (
    UPLOAD_FILE_NAME_MAX_LENGTH,
)
from app.domain.jobs.uploads import (
    InvalidUploadError,
)
from app.services.common.page_preparation import (
    count_pdf_pages,
)

FALLBACK_UPLOAD_FILE_NAME = "upload.pdf"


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


def display_file_name(raw_file_name: str | None) -> str:
    """The upload's file name as shown to the user: without folders, and not too long.

    Some browsers send a full Windows path (`C:` and folders); only the last part is kept. A
    missing or empty name becomes `upload.pdf`.
    """
    if raw_file_name is None:
        return FALLBACK_UPLOAD_FILE_NAME
    name_without_folders = raw_file_name.replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    trimmed_name = name_without_folders.strip()
    if trimmed_name == "":
        return FALLBACK_UPLOAD_FILE_NAME
    return trimmed_name[:UPLOAD_FILE_NAME_MAX_LENGTH]

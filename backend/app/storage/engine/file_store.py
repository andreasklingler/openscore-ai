"""Content-addressed file store for uploaded PDFs and rendered page images.

Files live below the data directory, named by the SHA-256 of their bytes:

    <data directory>/pdfs/<sha256>.pdf
    <data directory>/pages/<sha256>.png

The same file is stored once, and its hash doubles as a cache key for stored AI results
(see docs/adr/0003-content-addressed-file-store.md). Files are never changed after they are
written, so saving the same bytes again does nothing. A file is removed only when the last job
that used it is deleted.
"""

import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import ClassVar

from app.domain.jobs.content_hash import (
    ContentHash,
    content_hash_of_bytes,
)
from app.domain.shared.errors import (
    ErrorCode,
    OpenScoreError,
)

TEMPORARY_FILE_SUFFIX = ".partial"


class StoredFileKind(StrEnum):
    """The kinds of files in the store."""

    PDF = "pdf"
    PAGE_IMAGE = "page_image"


@dataclass(frozen=True, slots=True, kw_only=True)
class _StoredFileLayout:
    """Where files of one kind live: their folder below the data directory and their extension."""

    folder_name: str
    file_extension: str


_LAYOUT_BY_KIND: Mapping[StoredFileKind, _StoredFileLayout] = {
    StoredFileKind.PDF: _StoredFileLayout(folder_name="pdfs", file_extension=".pdf"),
    StoredFileKind.PAGE_IMAGE: _StoredFileLayout(folder_name="pages", file_extension=".png"),
}


class StoredFileMissingError(OpenScoreError):
    """A file the database refers to is not in the file store.

    Callers only ask for hashes they have stored, so a missing file means the data volume is
    broken or incomplete. That is not the user's fault: it is reported as an internal error.
    """

    error_code: ClassVar[ErrorCode] = ErrorCode.INTERNAL_ERROR
    http_status: ClassVar[HTTPStatus] = HTTPStatus.INTERNAL_SERVER_ERROR


class FileStore:
    """Saves and loads PDFs and page images by their content hash."""

    def __init__(self, *, data_directory: Path) -> None:
        """Create a store below the given data directory; folders are created on first save."""
        self._data_directory = data_directory

    def save_pdf(self, *, pdf_bytes: bytes) -> ContentHash:
        """Store an uploaded PDF and return its content hash."""
        return self._save(kind=StoredFileKind.PDF, content=pdf_bytes)

    def load_pdf(self, *, pdf_hash: ContentHash) -> bytes:
        """Return the bytes of the stored PDF with the given hash.

        Raises:
            StoredFileMissingError: No PDF with this hash is stored.
        """
        return self._load(kind=StoredFileKind.PDF, content_hash=pdf_hash)

    def save_page_image(self, *, png_bytes: bytes) -> ContentHash:
        """Store a rendered page image (PNG) and return its content hash."""
        return self._save(kind=StoredFileKind.PAGE_IMAGE, content=png_bytes)

    def load_page_image(self, *, image_hash: ContentHash) -> bytes:
        """Return the bytes of the stored page image with the given hash.

        Raises:
            StoredFileMissingError: No page image with this hash is stored.
        """
        return self._load(kind=StoredFileKind.PAGE_IMAGE, content_hash=image_hash)

    def delete_pdf(self, *, pdf_hash: ContentHash) -> None:
        """Remove the stored PDF with the given hash, if it is there."""
        self._path_of(kind=StoredFileKind.PDF, content_hash=pdf_hash).unlink(missing_ok=True)

    def delete_page_image(self, *, image_hash: ContentHash) -> None:
        """Remove the stored page image with the given hash, if it is there."""
        image_path = self._path_of(kind=StoredFileKind.PAGE_IMAGE, content_hash=image_hash)
        image_path.unlink(missing_ok=True)

    def _path_of(self, *, kind: StoredFileKind, content_hash: ContentHash) -> Path:
        """Return where a file of this kind and hash is (or would be) stored."""
        layout = _LAYOUT_BY_KIND[kind]
        folder = self._data_directory / layout.folder_name
        file_name = content_hash.sha256_hex + layout.file_extension
        return folder / file_name

    def _save(self, *, kind: StoredFileKind, content: bytes) -> ContentHash:
        """Write the content under its hash, unless a file with that hash is already stored."""
        content_hash = content_hash_of_bytes(content)
        target_path = self._path_of(kind=kind, content_hash=content_hash)
        if not target_path.exists():
            _write_file_atomically(target_path=target_path, content=content)
        return content_hash

    def _load(self, *, kind: StoredFileKind, content_hash: ContentHash) -> bytes:
        """Read the stored file of this kind and hash."""
        stored_path = self._path_of(kind=kind, content_hash=content_hash)
        try:
            return stored_path.read_bytes()
        except FileNotFoundError as error:
            message = f"A stored file is missing (kind: {kind})."
            raise StoredFileMissingError(message=message) from error


def _write_file_atomically(*, target_path: Path, content: bytes) -> None:
    """Write to a temporary file next to the target, then move it into place.

    The data is flushed to disk before the rename, so neither a crash nor a power loss leaves a
    truncated file under a valid hash name that later reads would trust. If the write fails,
    the temporary file is removed and the error is raised.
    """
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=target_path.parent, suffix=TEMPORARY_FILE_SUFFIX, delete=False
    ) as temporary_file:
        temporary_path = Path(temporary_file.name)
        temporary_file.write(content)
        temporary_file.flush()
        os.fsync(temporary_file.fileno())
    try:
        temporary_path.replace(target_path)
    except OSError:
        temporary_path.unlink(missing_ok=True)
        raise

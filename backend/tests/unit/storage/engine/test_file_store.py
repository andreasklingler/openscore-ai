from pathlib import Path

import pytest

from app.domain.jobs.content_hash import (
    content_hash_of_bytes,
)
from app.domain.shared.errors import (
    ErrorCode,
)
from app.storage.engine.file_store import (
    FileStore,
    StoredFileMissingError,
)

PDF_BYTES = b"%PDF-1.7 test upload"
PNG_BYTES = b"\x89PNG test page image"


@pytest.fixture
def file_store(tmp_path: Path) -> FileStore:
    return FileStore(data_directory=tmp_path)


def test_saved_pdf_loads_back_by_its_hash(file_store: FileStore) -> None:
    pdf_hash = file_store.save_pdf(pdf_bytes=PDF_BYTES)

    loaded_bytes = file_store.load_pdf(pdf_hash=pdf_hash)

    assert loaded_bytes == PDF_BYTES


def test_saved_page_image_loads_back_by_its_hash(file_store: FileStore) -> None:
    image_hash = file_store.save_page_image(png_bytes=PNG_BYTES)

    loaded_bytes = file_store.load_page_image(image_hash=image_hash)

    assert loaded_bytes == PNG_BYTES


def test_save_returns_the_content_hash_of_the_bytes(file_store: FileStore) -> None:
    pdf_hash = file_store.save_pdf(pdf_bytes=PDF_BYTES)

    assert pdf_hash == content_hash_of_bytes(PDF_BYTES)


def test_pdf_is_stored_as_pdfs_folder_hash_dot_pdf(file_store: FileStore, tmp_path: Path) -> None:
    pdf_hash = file_store.save_pdf(pdf_bytes=PDF_BYTES)

    expected_path = tmp_path / "pdfs" / f"{pdf_hash.sha256_hex}.pdf"
    assert expected_path.read_bytes() == PDF_BYTES


def test_page_image_is_stored_as_pages_folder_hash_dot_png(
    file_store: FileStore, tmp_path: Path
) -> None:
    image_hash = file_store.save_page_image(png_bytes=PNG_BYTES)

    expected_path = tmp_path / "pages" / f"{image_hash.sha256_hex}.png"
    assert expected_path.read_bytes() == PNG_BYTES


def test_saving_the_same_bytes_twice_stores_one_file(file_store: FileStore, tmp_path: Path) -> None:
    first_hash = file_store.save_pdf(pdf_bytes=PDF_BYTES)
    second_hash = file_store.save_pdf(pdf_bytes=PDF_BYTES)

    stored_files = list((tmp_path / "pdfs").iterdir())
    assert first_hash == second_hash
    assert stored_files == [tmp_path / "pdfs" / f"{first_hash.sha256_hex}.pdf"]


def test_saving_an_already_stored_file_keeps_the_existing_file(
    file_store: FileStore, tmp_path: Path
) -> None:
    pdf_hash = file_store.save_pdf(pdf_bytes=PDF_BYTES)
    stored_path = tmp_path / "pdfs" / f"{pdf_hash.sha256_hex}.pdf"
    # A rewrite renames a new file into place, which always gives it a new inode.
    inode_after_first_save = stored_path.stat().st_ino

    file_store.save_pdf(pdf_bytes=PDF_BYTES)

    assert stored_path.stat().st_ino == inode_after_first_save


def test_save_leaves_no_temporary_files_behind(file_store: FileStore, tmp_path: Path) -> None:
    file_store.save_page_image(png_bytes=PNG_BYTES)

    temporary_files = list((tmp_path / "pages").glob("*.partial"))
    assert temporary_files == []


def _fail_to_move_file(self: Path, target: Path) -> Path:
    message = "disk full"
    raise OSError(message)


def test_failed_save_leaves_neither_a_stored_nor_a_temporary_file(
    file_store: FileStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "replace", _fail_to_move_file)

    with pytest.raises(OSError, match="disk full"):
        file_store.save_pdf(pdf_bytes=PDF_BYTES)

    files_left_behind = list((tmp_path / "pdfs").iterdir())
    assert files_left_behind == []


def test_pdf_and_page_image_with_equal_bytes_are_stored_separately(
    file_store: FileStore,
) -> None:
    pdf_hash = file_store.save_pdf(pdf_bytes=PDF_BYTES)

    with pytest.raises(StoredFileMissingError):
        file_store.load_page_image(image_hash=pdf_hash)


def test_loading_a_missing_pdf_raises_an_internal_error(file_store: FileStore) -> None:
    missing_hash = content_hash_of_bytes(b"never saved")

    with pytest.raises(StoredFileMissingError) as raised:
        file_store.load_pdf(pdf_hash=missing_hash)

    assert raised.value.error_code is ErrorCode.INTERNAL_ERROR
    assert missing_hash.sha256_hex not in raised.value.message

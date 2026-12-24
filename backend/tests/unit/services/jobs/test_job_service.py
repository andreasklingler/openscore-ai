from app.domain.jobs.job import (
    UPLOAD_FILE_NAME_MAX_LENGTH,
)
from app.services.jobs.job_service import (
    FALLBACK_UPLOAD_FILE_NAME,
    display_file_name,
)


def test_display_file_name_keeps_a_plain_name() -> None:
    assert display_file_name("etude.pdf") == "etude.pdf"


def test_display_file_name_drops_windows_folders() -> None:
    assert display_file_name("C:\\scans\\etude.pdf") == "etude.pdf"


def test_display_file_name_drops_posix_folders() -> None:
    assert display_file_name("/home/me/etude.pdf") == "etude.pdf"


def test_display_file_name_falls_back_when_the_name_is_missing() -> None:
    assert display_file_name(None) == FALLBACK_UPLOAD_FILE_NAME


def test_display_file_name_falls_back_when_the_name_is_blank() -> None:
    assert display_file_name("  ") == FALLBACK_UPLOAD_FILE_NAME


def test_display_file_name_shortens_long_names() -> None:
    long_name = "a" * 300 + ".pdf"

    assert len(display_file_name(long_name)) == UPLOAD_FILE_NAME_MAX_LENGTH

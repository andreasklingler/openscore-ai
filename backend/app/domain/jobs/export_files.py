"""The file formats a job can be downloaded in, and the names of those files."""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from enum import StrEnum
from types import MappingProxyType

# Anything other than ASCII letters, digits, `-` and `_` is replaced, so the name is safe in a
# download header and on every file system.
UNSAFE_FILE_NAME_CHARACTERS = re.compile(r"[^A-Za-z0-9_-]+")
UNSAFE_CHARACTER_REPLACEMENT = "-"
UPLOAD_EXTENSION = ".pdf"
# Used when nothing safe is left of the upload's name, e.g. for `?.pdf`.
FALLBACK_FILE_NAME_STEM = "score"
# Upload names can be 255 characters long; the downloaded name stays shorter.
FILE_NAME_STEM_MAX_LENGTH = 100


class ExportFormat(StrEnum):
    """A file format a job can be downloaded in."""

    MUSICXML = "musicxml"
    """Uncompressed MusicXML, for notation programs."""

    MIDI = "midi"
    """A standard MIDI file, for playback."""

    PDF = "pdf"
    """The engraved score on A4 pages, for printing and reading."""


FILE_EXTENSIONS: Mapping[ExportFormat, str] = MappingProxyType(
    {
        ExportFormat.MUSICXML: ".musicxml",
        ExportFormat.MIDI: ".mid",
        ExportFormat.PDF: ".pdf",
    }
)


def export_file_name(*, upload_file_name: str, export_format: ExportFormat) -> str:
    """Name the downloaded file after the upload, made safe, e.g. `choir-piece.musicxml`.

    Args:
        upload_file_name: The name of the uploaded PDF, as shown in the job list.
        export_format: The format of the file, which picks the extension.

    Returns:
        The upload's name without `.pdf` and accents (`é` becomes `e`), with every run of
        characters other than ASCII letters, digits, `-` and `_` replaced by one `-`, at most
        100 characters long, and the format's extension. `score` stands in when nothing safe
        is left.
    """
    stem = _safe_file_name_stem(_remove_upload_extension(upload_file_name))
    return stem + FILE_EXTENSIONS[export_format]


def voice_sheet_archive_name(upload_file_name: str) -> str:
    """Name the ZIP file of all voice sheets, e.g. `choir-piece-voice-sheets.zip`."""
    stem = _safe_file_name_stem(_remove_upload_extension(upload_file_name))
    return f"{stem}-voice-sheets.zip"


def voice_sheet_file_names(*, upload_file_name: str, voice_names: Sequence[str]) -> tuple[str, ...]:
    """Name each voice sheet after the upload and its voice, e.g. `choir-piece-Alto.pdf`.

    Args:
        upload_file_name: The name of the uploaded PDF.
        voice_names: The voice name of each sheet. Two parts can have the same name.

    Returns:
        One file name per voice name, in their order, all different.
    """
    piece_stem = _safe_file_name_stem(_remove_upload_extension(upload_file_name))
    file_names: list[str] = []
    for voice_name in voice_names:
        stem = f"{piece_stem}-{_safe_file_name_stem(voice_name)}"
        file_names.append(_unused_file_name(stem=stem, taken_names=file_names))
    return tuple(file_names)


def _unused_file_name(*, stem: str, taken_names: Sequence[str]) -> str:
    """`stem.pdf`, or else `stem-2.pdf`, `stem-3.pdf`, ..."""
    file_name = f"{stem}.pdf"
    number = 1
    while file_name in taken_names:
        number += 1
        file_name = f"{stem}-{number}.pdf"
    return file_name


def _safe_file_name_stem(text: str) -> str:
    """Keep only what is safe in a file name, see `export_file_name`."""
    text_without_accents = _remove_accents(text)
    safe_text = UNSAFE_FILE_NAME_CHARACTERS.sub(UNSAFE_CHARACTER_REPLACEMENT, text_without_accents)
    shortened_text = safe_text[:FILE_NAME_STEM_MAX_LENGTH].strip(UNSAFE_CHARACTER_REPLACEMENT)
    return shortened_text or FALLBACK_FILE_NAME_STEM


def _remove_upload_extension(upload_file_name: str) -> str:
    """Drop a final `.pdf` in any letter case; other names are kept as they are."""
    if upload_file_name.lower().endswith(UPLOAD_EXTENSION):
        return upload_file_name[: -len(UPLOAD_EXTENSION)]
    return upload_file_name


def _remove_accents(text: str) -> str:
    """Split accented letters into letter and accent, then drop the accents.

    Letters without such a split, like `ß`, stay and are replaced later as unsafe.
    """
    decomposed_text = unicodedata.normalize("NFKD", text)
    return "".join(
        character for character in decomposed_text if not unicodedata.combining(character)
    )

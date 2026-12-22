"""The file formats a reviewed job can be downloaded in, and the names of those files."""

import re
import unicodedata
from collections.abc import Mapping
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
    """A file format a reviewed job can be downloaded in."""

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
    stem = _remove_upload_extension(upload_file_name)
    stem_without_accents = _remove_accents(stem)
    safe_stem = UNSAFE_FILE_NAME_CHARACTERS.sub(UNSAFE_CHARACTER_REPLACEMENT, stem_without_accents)
    shortened_stem = safe_stem[:FILE_NAME_STEM_MAX_LENGTH].strip(UNSAFE_CHARACTER_REPLACEMENT)
    if shortened_stem == "":
        shortened_stem = FALLBACK_FILE_NAME_STEM
    return shortened_stem + FILE_EXTENSIONS[export_format]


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

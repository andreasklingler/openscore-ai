import pytest

from app.domain.jobs.export_files import ExportFormat, export_file_name, voice_sheet_file_names


@pytest.mark.parametrize(
    ("export_format", "expected_file_name"),
    [(ExportFormat.MUSICXML, "choir-piece.musicxml"), (ExportFormat.MIDI, "choir-piece.mid")],
)
def test_file_name_replaces_the_pdf_extension_with_the_format_extension(
    export_format: ExportFormat, expected_file_name: str
) -> None:
    file_name = export_file_name(upload_file_name="choir-piece.pdf", export_format=export_format)

    assert file_name == expected_file_name


@pytest.mark.parametrize(
    ("upload_file_name", "expected_file_name"),
    [
        ("Ave verum (alto).pdf", "Ave-verum-alto.musicxml"),
        ("étude_no_2.PDF", "etude_no_2.musicxml"),
        ("Größe.pdf", "Gro-e.musicxml"),
        ('a"b;c.pdf', "a-b-c.musicxml"),
        ("scan.pdf.pdf", "scan-pdf.musicxml"),
        ("notes", "notes.musicxml"),
    ],
)
def test_file_name_keeps_only_letters_digits_dashes_and_underscores(
    upload_file_name: str, expected_file_name: str
) -> None:
    file_name = export_file_name(
        upload_file_name=upload_file_name, export_format=ExportFormat.MUSICXML
    )

    assert file_name == expected_file_name


@pytest.mark.parametrize("upload_file_name", ["?.pdf", ".pdf", "ßß.pdf", "東京.pdf", ""])
def test_file_name_falls_back_to_score_when_nothing_safe_is_left(upload_file_name: str) -> None:
    file_name = export_file_name(upload_file_name=upload_file_name, export_format=ExportFormat.MIDI)

    assert file_name == "score.mid"


def test_file_name_is_shortened_to_one_hundred_characters_before_the_extension() -> None:
    upload_file_name = "a" * 99 + " b" + "c" * 150 + ".pdf"

    file_name = export_file_name(
        upload_file_name=upload_file_name, export_format=ExportFormat.MUSICXML
    )

    assert file_name == "a" * 99 + ".musicxml"


def test_two_voices_of_the_same_name_get_two_voice_sheet_files() -> None:
    file_names = voice_sheet_file_names(
        upload_file_name="Messe.pdf", voice_names=("Horn", "Horn", "Baß")
    )

    assert file_names == ("Messe-Horn.pdf", "Messe-Horn-2.pdf", "Messe-Ba.pdf")

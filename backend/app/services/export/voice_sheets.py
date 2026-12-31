"""A sheet for every singer or player: which parts go on which sheet, and each sheet's PDF."""

import io
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.domain.jobs.export_files import (
    voice_sheet_archive_name,
    voice_sheet_file_names,
)
from app.domain.score.basics.element_id import ElementId
from app.domain.score.derived.calm_turns import measure_ids_of_calm_turns
from app.domain.score.derived.instrument_part import InstrumentChoice, part_for_instrument
from app.domain.score.derived.long_rests import long_rests_of_part
from app.domain.score.derived.transposed_score import transposed_score
from app.domain.score.derived.voice_sheet_score import voice_sheet_score
from app.domain.score.model.score import Part, Score
from app.exporters.musicxml.multiple_rests import musicxml_with_long_rests
from app.exporters.musicxml.music21_export import musicxml_for_voice_sheet_from_score
from app.exporters.pdf.pdf_export import pdf_from_musicxml, pdf_with_calm_turns_from_musicxml


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceSheetOptions:
    """How the user wants the sheets printed.

    Attributes:
        combines_long_rests: Rest bars in a row are printed as one bar with their number.
        turns_pages_at_rests: A page ends where the player rests, where possible.
        puts_shared_staff_on_one_sheet: Two voices that share a staff on the scan get one
            sheet between them.
        semitones: How far up (positive) or down the sheets are transposed.
    """

    combines_long_rests: bool
    turns_pages_at_rests: bool
    puts_shared_staff_on_one_sheet: bool
    semitones: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class InstrumentSheet:
    """One more sheet: a part written for another instrument."""

    part_id: ElementId
    choice: InstrumentChoice


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceSheetRequest:
    """The sheets the user asked for.

    Attributes:
        part_ids: The parts that get a sheet, all of them in the score.
        options: How the sheets are printed.
        instrument_sheets: Parts that also get a sheet for another instrument.
    """

    part_ids: tuple[ElementId, ...]
    options: VoiceSheetOptions
    instrument_sheets: tuple[InstrumentSheet, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceSheet:
    """One voice sheet.

    Attributes:
        voice_name: The voice or voices on it.
        pdf: The PDF file's bytes.
    """

    voice_name: str
    pdf: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceSheetArchive:
    """All asked-for voice sheets in one ZIP file.

    Attributes:
        file_name: The name to save it under.
        content: The ZIP file's bytes.
    """

    file_name: str
    content: bytes


def voice_sheet(
    *, score: Score, part_ids: Sequence[ElementId], options: VoiceSheetOptions
) -> VoiceSheet:
    """Engrave the sheet of the given parts.

    Args:
        score: The whole piece as stored.
        part_ids: The parts on the sheet, all of them in the score.
        options: How it is printed.
    """
    moved_score = transposed_score(score=score, semitones=options.semitones)
    sheet_score = voice_sheet_score(score=moved_score, part_ids=part_ids)
    return _engraved_sheet(sheet_score=sheet_score, options=options)


def _instrument_sheet(
    *, score: Score, instrument_sheet: InstrumentSheet, options: VoiceSheetOptions
) -> VoiceSheet:
    """Engrave one part rewritten for another instrument."""
    moved_score = transposed_score(score=score, semitones=options.semitones)
    sheet_score = voice_sheet_score(score=moved_score, part_ids=(instrument_sheet.part_id,))
    (part,) = sheet_score.parts
    instrument_part = part_for_instrument(part=part, choice=instrument_sheet.choice)
    instrument_score = replace(sheet_score, parts=(instrument_part,))
    return _engraved_sheet(sheet_score=instrument_score, options=options)


def _engraved_sheet(*, sheet_score: Score, options: VoiceSheetOptions) -> VoiceSheet:
    voice_name = ", ".join(part.name for part in sheet_score.parts)
    musicxml = musicxml_for_voice_sheet_from_score(score=sheet_score, voice_name=voice_name)
    # Bars are combined only on a sheet of one part: two players rarely rest the same bars.
    is_single_part = len(sheet_score.parts) == 1
    if options.combines_long_rests and is_single_part:
        long_rests = long_rests_of_part(sheet_score.parts[0])
        musicxml = musicxml_with_long_rests(musicxml=musicxml, long_rests=long_rests)
    if options.turns_pages_at_rests:
        calm_ids = measure_ids_of_calm_turns(sheet_score)
        pdf = pdf_with_calm_turns_from_musicxml(musicxml=musicxml, calm_ids=calm_ids)
    else:
        pdf = pdf_from_musicxml(musicxml)
    return VoiceSheet(voice_name=voice_name, pdf=pdf)


def voice_sheet_archive(
    *, score: Score, request: VoiceSheetRequest, upload_file_name: str
) -> VoiceSheetArchive:
    """Engrave every asked-for sheet and put the PDFs into one ZIP file.

    Args:
        score: The whole piece.
        request: The sheets to make.
        upload_file_name: The uploaded PDF's name, which the file names start with.

    """
    sheets = [
        voice_sheet(score=score, part_ids=sheet_part_ids, options=request.options)
        for sheet_part_ids in _part_ids_of_sheets(score=score, request=request)
    ]
    for instrument_sheet in request.instrument_sheets:
        sheets.append(
            _instrument_sheet(
                score=score, instrument_sheet=instrument_sheet, options=request.options
            )
        )
    file_names = voice_sheet_file_names(
        upload_file_name=upload_file_name, voice_names=[sheet.voice_name for sheet in sheets]
    )
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, mode="w", compression=zipfile.ZIP_DEFLATED) as zip_file:
        for file_name, sheet in zip(file_names, sheets, strict=True):
            zip_file.writestr(file_name, sheet.pdf)
    return VoiceSheetArchive(
        file_name=voice_sheet_archive_name(upload_file_name), content=archive.getvalue()
    )


def _part_ids_of_sheets(
    *, score: Score, request: VoiceSheetRequest
) -> tuple[tuple[ElementId, ...], ...]:
    """Each chosen part gets its own sheet, unless two that share a staff are put on one."""
    chosen_parts = [part for part in score.parts if part.element_id in request.part_ids]
    sheets: list[tuple[ElementId, ...]] = []
    placed_ids: set[ElementId] = set()
    for part in chosen_parts:
        if part.element_id in placed_ids:
            continue
        sheet_part_ids = _part_ids_of_sheet(part=part, request=request)
        sheets.append(sheet_part_ids)
        placed_ids.update(sheet_part_ids)
    return tuple(sheets)


def _part_ids_of_sheet(*, part: Part, request: VoiceSheetRequest) -> tuple[ElementId, ...]:
    """The part, and its staff partner if the user chose both and wants them together."""
    partner_id = part.shares_staff_with
    if partner_id is None:
        return (part.element_id,)
    is_partner_chosen = partner_id in request.part_ids
    if request.options.puts_shared_staff_on_one_sheet and is_partner_chosen:
        return (part.element_id, partner_id)
    return (part.element_id,)


def part_ids_of_preview(*, part: Part, options: VoiceSheetOptions) -> tuple[ElementId, ...]:
    """The sheet a voice is on when it and its staff partner are both chosen."""
    both_ids = (part.element_id, part.shares_staff_with)
    chosen_ids = tuple(part_id for part_id in both_ids if part_id is not None)
    request = VoiceSheetRequest(part_ids=chosen_ids, options=options)
    return _part_ids_of_sheet(part=part, request=request)

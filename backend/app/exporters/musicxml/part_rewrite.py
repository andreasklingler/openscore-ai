"""Write a changed score into the MusicXML file of an earlier version, part by part.

Writing a long score takes seconds, and a correction changes one part. MusicXML holds each part
in a `<part>` block of its own, with everything that depends on neighbouring bars inside it
(ties, slurs, accidentals, signatures), so only the blocks of changed parts are written again.

The result holds the same music as a whole new writing. One thing can differ: music21 numbers
slurs and hairpins through the whole score, and a part written alone starts at 1 again. MusicXML
pairs a start with its stop by that number within one part only, so each pair still matches.
"""

import re
from dataclasses import dataclass, replace

from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.instrument import Instrument
from app.domain.score.instruments.transposition import Transposition
from app.domain.score.model.score import Part, Score
from app.domain.score.views.staff_numbers import staff_numbers_of_part
from app.exporters.musicxml.music21_export import musicxml_from_score

_PART_BLOCK = re.compile(rb'<part id="[^"]*">.*?</part>', re.DOTALL)
"""One part's music. Text in the file is escaped, so no lyric can hold `</part>`."""

_PART_LIST_ENTRY = re.compile(rb'<score-part id="[^"]*">.*?</score-part>', re.DOTALL)
_INSTRUMENT_ID = re.compile(rb'<score-instrument id="([^"]*)"')


@dataclass(frozen=True, slots=True, kw_only=True)
class WrittenScore:
    """A score and the MusicXML file written from it."""

    score: Score
    musicxml: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class _PartListing:
    """What a file says about a part outside its music."""

    element_id: ElementId
    name: str
    instrument: Instrument | None
    transposition: Transposition | None
    staff_numbers: tuple[int, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _FileOutline:
    """Everything of a score that the file holds outside the parts' music."""

    title: str | None
    composer: str | None
    date_text: str | None
    part_listings: tuple[_PartListing, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _WrittenPart:
    """Where one part is in a file: its block of music and the ids music21 gave it."""

    block: bytes
    opening_tag: bytes
    instrument_ids: tuple[bytes, ...]


def musicxml_from_earlier_writing(*, earlier: WrittenScore, score: Score) -> bytes:
    """A part whose music is unchanged is taken over from the earlier file.

    The whole file is written if anything outside the parts' music changed: title, composer,
    date, or which parts there are and how each is named, played and laid out on staves.

    Args:
        earlier: An earlier version of the score and its file.
        score: The score to write.

    Returns:
        The MusicXML file of `score`, UTF-8 encoded.

    Raises:
        ElementIdsNotWrittenError: If an element id did not make it into a written part.
    """
    if _file_outline(score) != _file_outline(earlier.score):
        return musicxml_from_score(score)
    musicxml = earlier.musicxml
    parts_as_written = zip(score.parts, earlier.score.parts, _written_parts(musicxml), strict=True)
    for part, earlier_part, written_part in parts_as_written:
        is_part_changed = part != earlier_part
        if is_part_changed:
            new_block = _block_for(part=part, score=score, replaced=written_part)
            musicxml = musicxml.replace(written_part.block, new_block)
    return musicxml


def _file_outline(score: Score) -> _FileOutline:
    return _FileOutline(
        title=score.title,
        composer=score.composer,
        date_text=score.date_text,
        part_listings=tuple(_part_listing(part) for part in score.parts),
    )


def _part_listing(part: Part) -> _PartListing:
    return _PartListing(
        element_id=part.element_id,
        name=part.name,
        instrument=part.instrument,
        transposition=part.transposition,
        staff_numbers=staff_numbers_of_part(part),
    )


def _written_parts(musicxml: bytes) -> list[_WrittenPart]:
    """The parts of a file in score order."""
    blocks: list[bytes] = _PART_BLOCK.findall(musicxml)
    list_entries: list[bytes] = _PART_LIST_ENTRY.findall(musicxml)
    written_parts: list[_WrittenPart] = []
    for block, list_entry in zip(blocks, list_entries, strict=True):
        opening_tag = block[: block.index(b">") + 1]
        instrument_ids = tuple(_INSTRUMENT_ID.findall(list_entry))
        written_part = _WrittenPart(
            block=block, opening_tag=opening_tag, instrument_ids=instrument_ids
        )
        written_parts.append(written_part)
    return written_parts


def _block_for(*, part: Part, score: Score, replaced: _WrittenPart) -> bytes:
    """Write one part alone, under the ids the file already lists it with."""
    # A part that shares a staff must name its partner, which is not written here.
    part_alone = replace(part, shares_staff_with=None)
    (written_part,) = _written_parts(musicxml_from_score(replace(score, parts=(part_alone,))))
    # music21 makes up new part and instrument ids on every writing.
    block = written_part.block.replace(written_part.opening_tag, replaced.opening_tag)
    id_pairs = zip(written_part.instrument_ids, replaced.instrument_ids, strict=True)
    for new_id, listed_id in id_pairs:
        block = block.replace(new_id, listed_id)
    return block

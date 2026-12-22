"""The whole piece: a score made of parts, each made of measures.

Measures belong to parts, like MusicXML's part-wise layout. A full score is several parts with
the same measure indexes.
"""

from dataclasses import dataclass

from app.domain.score.element_id import ElementId, require_valid_element_id
from app.domain.score.events import notes_and_rests_of_event
from app.domain.score.instrument import Instrument
from app.domain.score.measure import FIRST_MEASURE_INDEX, Measure
from app.domain.score.voice_type import VoiceLineType, VoiceType
from app.domain.validation import InvalidDomainValueError, require_not_empty, require_unique


@dataclass(frozen=True, slots=True, kw_only=True)
class Part:
    """One part of the score, e.g. a soprano line.

    Attributes:
        element_id: Stable id, unique within the score, e.g. `P1`.
        name: The part name shown to the user and written to exports.
        voice_type: The choir voice that sings the part, if known. `None` also for a part shared
            by two voices and for a voice that is none of the four, such as a baritone.
        instrument: The instrument that plays the part, if known. A part has a voice type or an
            instrument, never both.
        voice_line_types: Who sings each voice line of a part shared by several voices, such as
            S/A, at most one per voice number. Empty for every other part; a part that has them
            has no `voice_type` and no `instrument`.
        shares_staff_with: The other part written on the same staff, for the two parts a
            shared staff was split into; `None` otherwise.
        measures: The measures in order, at least one, with indexes 0, 1, 2, ...
    """

    element_id: ElementId
    name: str
    voice_type: VoiceType | None = None
    instrument: Instrument | None = None
    voice_line_types: tuple[VoiceLineType, ...] = ()
    shares_staff_with: ElementId | None = None
    measures: tuple[Measure, ...]

    def __post_init__(self) -> None:
        """Check the element id, the voices or instrument, and that measure indexes have no gaps."""
        require_valid_element_id(self.element_id)
        self._require_voice_line_types_alone()
        if self.voice_type is not None and self.instrument is not None:
            message = (
                "a part must not have both a voice type and an instrument, "
                f"got {self.voice_type} and {self.instrument}"
            )
            raise InvalidDomainValueError(message)
        require_not_empty(field_name="measures", values=self.measures)
        actual_indexes = [measure.index for measure in self.measures]
        expected_indexes = list(
            range(FIRST_MEASURE_INDEX, FIRST_MEASURE_INDEX + len(self.measures))
        )
        if actual_indexes != expected_indexes:
            message = f"measure indexes must run 0, 1, 2, ... in order, got {actual_indexes}"
            raise InvalidDomainValueError(message)

    def _require_voice_line_types_alone(self) -> None:
        if not self.voice_line_types:
            return
        if self.voice_type is not None or self.instrument is not None:
            message = "a part with voice line types must not have a voice type or an instrument"
            raise InvalidDomainValueError(message)
        voice_numbers = [line_type.voice_number for line_type in self.voice_line_types]
        require_unique(field_name="voice line type numbers", values=voice_numbers)


@dataclass(frozen=True, slots=True, kw_only=True)
class Score:
    """A whole piece of music. Immutable: applying a fix creates a new `Score`.

    Attributes:
        title: The title, if known.
        composer: The composer, if known.
        date_text: The date or year as written on the sheet, e.g. "Ostern 1891", if known.
        parts: The parts, at least one, all with the same number of measures. Every element id
            in them is unique.
    """

    title: str | None = None
    composer: str | None = None
    date_text: str | None = None
    parts: tuple[Part, ...]

    def __post_init__(self) -> None:
        """Check that there is at least one part, measure counts match and ids are unique."""
        require_not_empty(field_name="parts", values=self.parts)
        measure_counts = {len(part.measures) for part in self.parts}
        if len(measure_counts) > 1:
            message = f"all parts must have the same number of measures, got {measure_counts}"
            raise InvalidDomainValueError(message)
        all_element_ids = element_ids_in_parts(self.parts)
        require_unique(field_name="element ids", values=all_element_ids)
        self._require_shared_staves_with_other_parts()

    def _require_shared_staves_with_other_parts(self) -> None:
        parts_by_id = {part.element_id: part for part in self.parts}
        for part in self.parts:
            if part.shares_staff_with is None:
                continue
            partner = parts_by_id.get(part.shares_staff_with)
            is_linked_back = partner is not None and partner.shares_staff_with == part.element_id
            if partner is part or not is_linked_back:
                message = f"part {part.element_id} and the part it shares a staff with must name "
                message += f"each other, got {part.shares_staff_with}"
                raise InvalidDomainValueError(message)


def element_ids_in_parts(parts: tuple[Part, ...]) -> list[ElementId]:
    """Return the ids of all parts, measures, notes and rests, in score order.

    Args:
        parts: The parts to collect ids from.

    Returns:
        Every element id, including duplicates, so a caller can check uniqueness.
    """
    element_ids: list[ElementId] = []
    for part in parts:
        element_ids.append(part.element_id)
        for measure in part.measures:
            element_ids.append(measure.element_id)
            element_ids.extend(_element_ids_in_measure_events(measure))
    return element_ids


def _element_ids_in_measure_events(measure: Measure) -> list[ElementId]:
    element_ids: list[ElementId] = []
    for voice in measure.voices:
        for event in voice.events:
            element_ids.extend(element.element_id for element in notes_and_rests_of_event(event))
    return element_ids

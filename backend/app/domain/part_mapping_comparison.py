"""Check, system by system, that the AI gave each staff to the right part.

Reading several parts means deciding which staff of a system belongs to which part. A wrong
mapping shows as a transcribed part whose music in that system is closer to another answer-key
part than to the one at its own place. The evaluation counts the systems where every part is
mapped right (docs/spec/modules/evaluation.md#part-mapping).

Answer keys have no systems, so the systems come from the transcribed score: its measures are
grouped by the page and system they were read from. Measures are matched by index, the same
in every part and in the answer key.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.score.measure import Measure
from app.domain.score.provenance import FIRST_PAGE_NUMBER
from app.domain.score.score import Score
from app.domain.score_comparison import ComparedPart, ComparedScore, edit_distance_of_events
from app.domain.validation import InvalidDomainValueError, require_at_least


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedSystem:
    """The measures the AI read from one system of a page.

    Attributes:
        page_number: The page, counted from 1.
        system_number: The system on the page, counted from 1 from the top; `None` when the
            reading gave no system numbers (the v1 reading), so the whole page is one system.
        measure_indexes: The measures of the system, in order, at least one.
    """

    page_number: int
    system_number: int | None
    measure_indexes: tuple[int, ...]

    def __post_init__(self) -> None:
        """Check the page number and that the system has measures."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        if not self.measure_indexes:
            message = "a system must have at least one measure"
            raise InvalidDomainValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartMappingComparison:
    """How many systems have every part mapped to the right staff.

    Attributes:
        system_count: The systems checked.
        wrongly_mapped_systems: The systems where at least one part is mapped wrong, or the
            number of parts differs from the answer key.
    """

    system_count: int
    wrongly_mapped_systems: tuple[ComparedSystem, ...]

    def correctly_mapped_system_count(self) -> int:
        """The systems where every part is mapped right."""
        return self.system_count - len(self.wrongly_mapped_systems)


def compared_systems_from_score(score: Score) -> tuple[ComparedSystem, ...]:
    """Group the measures of the score by the page and system they were read from.

    All parts share measure indexes, so the first part's measures stand for all parts.
    Neighbouring measures with the same page and system number form one system.
    """
    systems: list[ComparedSystem] = []
    for measure in score.parts[0].measures:
        if systems and _belongs_to_system(measure=measure, system=systems[-1]):
            last_system = systems[-1]
            systems[-1] = ComparedSystem(
                page_number=last_system.page_number,
                system_number=last_system.system_number,
                measure_indexes=(*last_system.measure_indexes, measure.index),
            )
        else:
            systems.append(
                ComparedSystem(
                    page_number=measure.provenance.page_number,
                    system_number=measure.provenance.system_number,
                    measure_indexes=(measure.index,),
                )
            )
    return tuple(systems)


def _belongs_to_system(*, measure: Measure, system: ComparedSystem) -> bool:
    is_same_page = measure.provenance.page_number == system.page_number
    is_same_system = measure.provenance.system_number == system.system_number
    return is_same_page and is_same_system


def compare_part_mapping(
    *, transcribed: ComparedScore, answer_key: ComparedScore, systems: Sequence[ComparedSystem]
) -> PartMappingComparison:
    """Check the part mapping of every system.

    A system is mapped right when the transcription has as many parts as the answer key, and
    each transcribed part's events in the system are at least as close (by edit distance) to
    the answer-key part at its own place as to any other answer-key part. Ties count as right,
    so systems where parts look alike, e.g. all resting, are not counted as wrong.

    Args:
        transcribed: What the AI read.
        answer_key: The correct transcription.
        systems: The systems of the transcribed score.

    Returns:
        The number of systems and the wrongly mapped ones.
    """
    wrongly_mapped_systems = tuple(
        system
        for system in systems
        if not _is_system_mapped_right(
            transcribed=transcribed, answer_key=answer_key, system=system
        )
    )
    return PartMappingComparison(
        system_count=len(systems), wrongly_mapped_systems=wrongly_mapped_systems
    )


def _is_system_mapped_right(
    *, transcribed: ComparedScore, answer_key: ComparedScore, system: ComparedSystem
) -> bool:
    if len(transcribed.parts) != len(answer_key.parts):
        return False
    measure_indexes = frozenset(system.measure_indexes)
    for part_index, transcribed_part in enumerate(transcribed.parts):
        distances = _distances_to_answer_key_parts(
            transcribed_part=transcribed_part,
            answer_key_parts=answer_key.parts,
            measure_indexes=measure_indexes,
        )
        distance_to_own_part = distances[part_index]
        if distance_to_own_part > min(distances):
            return False
    return True


def _distances_to_answer_key_parts(
    *,
    transcribed_part: ComparedPart,
    answer_key_parts: tuple[ComparedPart, ...],
    measure_indexes: frozenset[int],
) -> list[int]:
    """The edit distance of the part's events in the measures to each answer-key part's."""
    transcribed_events = transcribed_part.events_in_measures(measure_indexes)
    return [
        edit_distance_of_events(
            transcribed=transcribed_events,
            answer_key=answer_key_part.events_in_measures(measure_indexes),
        )
        for answer_key_part in answer_key_parts
    ]

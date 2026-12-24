"""Check, system by system, that the AI gave each staff to the right part.

Reading several parts means deciding which staff of a system belongs to which part. A wrong
mapping shows as an assignment of transcribed parts to answer-key parts that fits the music of
that system better than the one the AI gave. The evaluation counts the systems where every
part is mapped right (docs/spec/modules/evaluation.md#part-mapping).

Answer keys have no systems, so the systems come from the transcribed score: its measures are
grouped by the page and system they were read from. Measures are matched by index, the same
in every part and in the answer key.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby, permutations

from app.domain.comparison.score_comparison import (
    ComparedEvent,
    ComparedScore,
)
from app.domain.comparison.sequence_alignment import (
    SequencePair,
    edit_distance_of_sequences,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.score.basics.score_position import (
    FIRST_MEASURE_INDEX,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ComparedSystem:
    """The measures the AI read from one system of a page.

    Attributes:
        page_number: The page, counted from 1.
        system_number: The system on the page, counted from 1 from the top; `None` when the
            score has no system numbers, so the whole page is one system.
        measure_indexes: The measures of the system, increasing, at least one.
    """

    page_number: int
    system_number: int | None
    measure_indexes: tuple[int, ...]

    def __post_init__(self) -> None:
        """Check the page number and that the system has measures in increasing order."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        if not self.measure_indexes:
            message = "a system must have at least one measure"
            raise InvalidDomainValueError(message)
        require_at_least(
            field_name="measure_indexes",
            value=self.measure_indexes[0],
            minimum=FIRST_MEASURE_INDEX,
        )
        measure_indexes = list(self.measure_indexes)
        if measure_indexes != sorted(set(measure_indexes)):
            message = f"measure indexes must be increasing, got {measure_indexes}"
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
    measures_by_system = groupby(score.parts[0].measures, key=_page_and_system_number)
    return tuple(
        ComparedSystem(
            page_number=page_number,
            system_number=system_number,
            measure_indexes=tuple(measure.index for measure in measures),
        )
        for (page_number, system_number), measures in measures_by_system
    )


def _page_and_system_number(measure: Measure) -> tuple[int, int | None]:
    return (measure.provenance.page_number, measure.provenance.system_number)


def compare_part_mapping(
    *, transcribed: ComparedScore, answer_key: ComparedScore, systems: Sequence[ComparedSystem]
) -> PartMappingComparison:
    """Check the part mapping of every system.

    A system is mapped right when the transcription has as many parts as the answer key, and
    no other assignment of transcribed parts to answer-key parts fits the system's music
    better than the one the AI gave (part 1 to part 1, and so on). The fit of an assignment is
    the summed edit distance of each transcribed part's events in the system to its
    answer-key part's. Looking at the whole assignment, not part by part, keeps notes the AI
    missed from counting as a wrong mapping: a soprano staff of quick notes read almost empty
    is still closer as a whole to the soprano than swapped with a slow alto. Ties count as
    right, so systems where parts look alike, e.g. all resting, are not counted as wrong.

    Every assignment is tried, which is quick for choir scores (24 for SATB); scores with many
    more parts (v7) need a faster assignment method.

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


type _DistanceTable = list[list[int]]
"""`distances[t][a]`: edit distance of transcribed part t to answer-key part a in a system."""


def _is_system_mapped_right(
    *, transcribed: ComparedScore, answer_key: ComparedScore, system: ComparedSystem
) -> bool:
    if len(transcribed.parts) != len(answer_key.parts):
        return False
    distances = _distance_table(transcribed=transcribed, answer_key=answer_key, system=system)
    part_indexes = range(len(transcribed.parts))
    given_assignment_cost = _assignment_cost(distances=distances, assignment=tuple(part_indexes))
    cheapest_assignment_cost = min(
        _assignment_cost(distances=distances, assignment=assignment)
        for assignment in permutations(part_indexes)
    )
    return given_assignment_cost <= cheapest_assignment_cost


def _distance_table(
    *, transcribed: ComparedScore, answer_key: ComparedScore, system: ComparedSystem
) -> _DistanceTable:
    """The edit distance of every transcribed part to every answer-key part in the system."""
    measure_indexes = frozenset(system.measure_indexes)
    answer_key_events = [part.events_in_measures(measure_indexes) for part in answer_key.parts]
    distances: _DistanceTable = []
    for transcribed_part in transcribed.parts:
        transcribed_events = transcribed_part.events_in_measures(measure_indexes)
        distances.append(
            [
                _edit_distance(transcribed_events=transcribed_events, answer_key_events=events)
                for events in answer_key_events
            ]
        )
    return distances


def _edit_distance(
    *,
    transcribed_events: tuple[ComparedEvent, ...],
    answer_key_events: tuple[ComparedEvent, ...],
) -> int:
    sequence_pair = SequencePair(transcribed=transcribed_events, answer_key=answer_key_events)
    return edit_distance_of_sequences(sequence_pair)


def _assignment_cost(*, distances: _DistanceTable, assignment: tuple[int, ...]) -> int:
    """The summed distance when transcribed part t is taken as answer-key part assignment[t]."""
    return sum(
        distances[transcribed_index][answer_key_index]
        for transcribed_index, answer_key_index in enumerate(assignment)
    )

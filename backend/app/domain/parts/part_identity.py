"""A part's id, name and what plays or sings it, as part assignment decides it."""

from dataclasses import dataclass

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
    VoiceType,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartIdentity:
    """A part's id and name.

    Part assignment gives one per part.

    Attributes:
        element_id: The part's id, the one `app.domain.assembly.voice_assembly` puts into the part's
            element ids, e.g. `P1`.
        name: The part name shown to the user and written to exports.
        instrument: The instrument that plays the part, if known.
        transposition: How the instrument transposes, if it does.
        voice_type: The choir voice that sings the part, if known.
        voice_line_types: Who sings each voice line of a part shared by two singers.
        shares_staff_with: The other part on the same staff, for a split shared staff.
    """

    element_id: ElementId
    name: str
    instrument: Instrument | None = None
    transposition: Transposition | None = None
    voice_type: VoiceType | None = None
    voice_line_types: tuple[VoiceLineType, ...] = ()
    shares_staff_with: ElementId | None = None

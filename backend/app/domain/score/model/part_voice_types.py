"""Who sings the voice lines of a part, as far as it is known."""

from app.domain.score.instruments.voice_type import (
    VoiceType,
    voice_type_from_part_name,
)
from app.domain.score.model.score import (
    Part,
)


def voice_type_of_voice_line(*, part: Part, voice_number: int) -> VoiceType | None:
    """Return the voice type that sings one voice line of a part.

    A shared part with voice line types answers per voice line, and None for a line without one.
    Otherwise the part's voice type counts for every line. Only a part without voice type and
    instrument uses its name, so an instrument part never gets a choir voice, even if its name
    starts like one, such as `Bass clarinet`.

    Args:
        part: The part.
        voice_number: The voice line within the part, counted from 1.

    Returns:
        The voice type, or None when it is unknown.
    """
    if part.voice_line_types:
        types_by_number = {
            line_type.voice_number: line_type.voice_type for line_type in part.voice_line_types
        }
        return types_by_number.get(voice_number)
    return _whole_part_voice_type(part)


def _whole_part_voice_type(part: Part) -> VoiceType | None:
    """Return the one voice type of a part without voice line types."""
    if part.voice_type is not None:
        return part.voice_type
    if part.instrument is not None:
        return None
    return voice_type_from_part_name(part.name)


def voice_types_of_part(part: Part) -> tuple[VoiceType, ...]:
    """Return every voice type known to sing in a part.

    Args:
        part: The part.

    Returns:
        The voice types of its voice line types, or else the one voice type of the whole part;
        empty when none is known.
    """
    if part.voice_line_types:
        return tuple(line_type.voice_type for line_type in part.voice_line_types)
    whole_part_type = _whole_part_voice_type(part)
    return () if whole_part_type is None else (whole_part_type,)

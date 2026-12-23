"""Experiment only, not for merge: a short answer format for reading a page.

The AI writes each voice of a measure as one string instead of one JSON object per note.
`page_from_compact` turns the answer back into the app's `VoicedPageOutput`, so the rest of the
app could use it unchanged.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.duration import NoteValue
from app.domain.score.signatures import Clef
from app.llm.output_model import OutputModel
from app.llm.transcription.voiced_output_schema import VoicedPageOutput

DURATION_CODES = {
    "whole": "1",
    "half": "2",
    "quarter": "4",
    "eighth": "8",
    "sixteenth": "16",
    "thirty_second": "32",
    "sixty_fourth": "64",
}
SURE_CONFIDENCE = 0.95
UNSURE_CONFIDENCE = 0.5
THOUSAND = 1000
HALF_HEAD_WIDTH = 6
_HEAD = re.compile(r"^([A-G](?:##|#|bb|b)?[0-9])(~?)$")


class BoxStyle(StrEnum):
    """How much of each note's position the answer holds."""

    FULL = "full"
    X_ONLY = "x_only"


class CompactMeasure(OutputModel):
    """One measure of one staff."""

    printed_number: str | None
    time_signature: str | None
    key_fifths: int | None
    clef: Clef | None
    multi_measure_rest_count: int | None
    box: list[int]
    voices: list[str]


class CompactStaff(OutputModel):
    """One staff of one system."""

    system_number: int
    staff_number: int
    part_label: str | None
    measures: list[CompactMeasure]


class CompactPage(OutputModel):
    """The whole page."""

    title: str | None
    composer: str | None
    date_text: str | None
    staves: list[CompactStaff]


_BOX_RULES = {
    BoxStyle.FULL: (
        "`@x0,y0,x1,y1`: the box around the note head and stem (or the rest), as whole numbers "
        "from 0 to 1000 relative to the page width and height."
    ),
    BoxStyle.X_ONLY: (
        "`@x`: the horizontal centre of the note head (or rest), a whole number from 0 to 1000 "
        "relative to the page width."
    ),
}

_FORMAT_SECTION = """## How to write the answer

The rules above name fields such as `kind`, `pitch`, `note_value` and `dots`. Here they are
written in a short form. Each entry of a measure's `voices` is one string: the events of one
voice in time order, separated by single spaces. The first string is voice 1 (upper), the second
voice 2.

One event is `HEADS:LENGTH@POSITION`:

- HEADS: a pitch such as `F#4` or `Bb3`; a chord as pitches joined by `+`, such as `C4+E4`;
  `r` for a rest; `R` for a rest that fills the whole measure. Put `~` right after a pitch that
  is tied to the next note.
- LENGTH: `1` whole, `2` half, `4` quarter, `8` eighth, `16`, `32`, `64`, followed by
  one `.` per dot.
- POSITION: {box_rule}
- Where you are unsure about an event, add `?` at its very end, and after it each other reading
  you consider as `|HEADS:LENGTH`.

Example of one voice: `r:4{a} E4:4{b} G4~:4.{c} A4:8{d}?|G4:8`

`time_signature` is written like `4/4`. `key_fifths` is the number of sharps (negative for
flats). `box` of a measure is `[x0, y0, x1, y1]` from 0 to 1000. A measure without even a rest
has an empty `voices` list.
"""


def compact_instructions(*, verbose_instructions: str, box_style: BoxStyle) -> str:
    """Replace the box section of the app's prompt with the short answer format."""
    before_boxes, after_heading = verbose_instructions.split("## Boxes", maxsplit=1)
    next_heading = after_heading.find("\n## ")
    rest = "" if next_heading < 0 else after_heading[next_heading:]
    examples = (
        ["@510,100,529,112", "@541,104,549,128", "@575,99,585,119", "@606,97,617,120"]
        if box_style is BoxStyle.FULL
        else ["@519", "@545", "@580", "@611"]
    )
    section = _FORMAT_SECTION.format(
        box_rule=_BOX_RULES[box_style], a=examples[0], b=examples[1], c=examples[2], d=examples[3]
    )
    return f"{before_boxes.rstrip()}\n\n{section}{rest}"


@dataclass(frozen=True, slots=True, kw_only=True)
class ConvertedPage:
    """The answer in the app's form, and the events that could not be understood."""

    page: VoicedPageOutput
    unreadable_events: list[str]


def _box(*, position: str, measure_box: list[int]) -> dict[str, float]:
    numbers = [int(number) for number in position.split(",") if number]
    if len(numbers) == 4:
        x0, y0, x1, y1 = numbers
    else:
        centre = numbers[0] if numbers else measure_box[0] + HALF_HEAD_WIDTH
        x0, x1 = centre - HALF_HEAD_WIDTH, centre + HALF_HEAD_WIDTH
        y0, y1 = measure_box[1], measure_box[3]
    x0, y0 = min(max(x0, 0), THOUSAND - 1), min(max(y0, 0), THOUSAND - 1)
    x1, y1 = min(max(x1, x0 + 1), THOUSAND), min(max(y1, y0 + 1), THOUSAND)
    return {"x0": x0 / THOUSAND, "y0": y0 / THOUSAND, "x1": x1 / THOUSAND, "y1": y1 / THOUSAND}


def _length(text: str) -> tuple[NoteValue, int]:
    code = text.rstrip(".")
    names = {value: key for key, value in DURATION_CODES.items()}
    return NoteValue(names[code]), len(text) - len(code)


def _reading(token: str) -> dict[str, object]:
    """Turn `HEADS:LENGTH` into the fields shared by events and alternatives."""
    heads, length = token.split(":", maxsplit=1)
    note_value, dots = _length(length)
    if heads in {"r", "R"}:
        return {
            "kind": "rest",
            "note_value": note_value,
            "dots": dots,
            "is_full_measure": heads == "R",
        }
    matches = [_HEAD.match(head) for head in heads.split("+")]
    if any(match is None for match in matches):
        raise ValueError(token)
    pitches = [(match.group(1), match.group(2) == "~") for match in matches if match]
    if len(pitches) == 1:
        pitch, tied = pitches[0]
        return {
            "kind": "note",
            "pitch": pitch,
            "note_value": note_value,
            "dots": dots,
            "tied_to_next": tied,
        }
    return {"kind": "chord", "note_value": note_value, "dots": dots, "pitches": pitches}


def _event(*, token: str, measure_box: list[int]) -> dict[str, object]:
    main, *others = token.split("|")
    is_unsure = main.endswith("?") or bool(others)
    main = main.rstrip("?")
    body, _, position = main.partition("@")
    body = body.rstrip("?")
    confidence = UNSURE_CONFIDENCE if is_unsure else SURE_CONFIDENCE
    box = _box(position=position.rstrip("?"), measure_box=measure_box)
    event = _reading(body)
    if event["kind"] == "chord":
        pitches = event.pop("pitches")
        assert isinstance(pitches, list)
        event["notes"] = [
            {
                "pitch": pitch,
                "tied_to_next": tied,
                "box": box,
                "confidence": confidence,
                "alternatives": [],
            }
            for pitch, tied in pitches
        ]
        return event
    alternatives: list[dict[str, object]] = []
    for other in others:
        reading = _reading(other.partition("@")[0].rstrip("?"))
        if reading["kind"] != "chord":
            alternatives.append({**reading, "confidence": UNSURE_CONFIDENCE})
    return {**event, "box": box, "confidence": confidence, "alternatives": alternatives}


def page_from_compact(*, answer: CompactPage) -> ConvertedPage:
    """Turn a short answer into the app's page output; unreadable events are listed, not kept."""
    unreadable: list[str] = []
    staves: list[dict[str, object]] = []
    for staff in answer.staves:
        measures: list[dict[str, object]] = []
        for measure in staff.measures:
            voices: list[dict[str, object]] = []
            for voice_number, text in enumerate(measure.voices[:2], start=1):
                events: list[dict[str, object]] = []
                for token in text.split():
                    try:
                        events.append(_event(token=token, measure_box=measure.box))
                    except (ValueError, KeyError, IndexError):
                        unreadable.append(token)
                voices.append(
                    {"voice_number": voice_number, "stem_direction": None, "events": events}
                )
            time = None
            if measure.time_signature and "/" in measure.time_signature:
                beats, unit = measure.time_signature.split("/", maxsplit=1)
                time = {"beats": int(beats), "beat_unit": int(unit)}
            key = None if measure.key_fifths is None else {"fifths": measure.key_fifths}
            count = measure.multi_measure_rest_count
            measures.append(
                {
                    "printed_number": measure.printed_number,
                    "time_signature": time,
                    "key_signature": key,
                    "clef": measure.clef,
                    "multi_measure_rest_count": count if count and count > 1 else None,
                    "box": _box(position=",".join(map(str, measure.box)), measure_box=measure.box),
                    "confidence": SURE_CONFIDENCE,
                    "voices": voices,
                }
            )
        staves.append(
            {
                "system_number": staff.system_number,
                "staff_number": staff.staff_number,
                "part_label": staff.part_label,
                "measures": measures,
            }
        )
    page = VoicedPageOutput.model_validate(
        {
            "title": answer.title,
            "composer": answer.composer,
            "date_text": answer.date_text,
            "staves": staves,
        }
    )
    return ConvertedPage(page=page, unreadable_events=unreadable)

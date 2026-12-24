"""Keep music21 from moving what overfills a bar into the next bar.

A bar with too many beats must be written as it was read. While making notation, music21 cuts
the note that crosses the bar line in two and puts the second half into the next bar, under the
same element id, so the export fails. It offers no setting against that, so its `makeTies` step
is replaced by one that steps aside while this app writes a file. Our own ties come from
`tie_marks`.
"""

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

from music21 import stream as music21_stream
from music21.base import Music21Object
from music21.note import GeneralNote
from music21.stream import makeNotation

_keeps_bars_as_read = ContextVar("keeps_bars_as_read", default=False)
# music21 annotates `makeTies` only in part; the replacement passes its arguments through.
_music21_make_ties = makeNotation.makeTies  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]


# The parameter names are music21's own: its callers pass them by name.
def _make_ties_unless_bars_are_kept(  # noqa: PLR0913
    s: music21_stream.Stream[Music21Object],
    meterStream: music21_stream.Stream[Music21Object] | None = None,  # noqa: N803
    inPlace: bool = False,  # noqa: N803, FBT001, FBT002
    displayTiedAccidentals: bool = False,  # noqa: N803, FBT001, FBT002
    classFilterList: tuple[type[Music21Object], ...] = (GeneralNote,),  # noqa: N803
) -> object:
    if not _keeps_bars_as_read.get():
        return _music21_make_ties(
            s,
            meterStream=meterStream,
            inPlace=inPlace,
            displayTiedAccidentals=displayTiedAccidentals,
            classFilterList=classFilterList,
        )
    # The other thing `makeTies` does, which the voice numbers of a file rely on.
    for measure in s.getElementsByClass(music21_stream.Measure):
        measure.flattenUnnecessaryVoices(inPlace=True)
    return None


makeNotation.makeTies = _make_ties_unless_bars_are_kept


@contextmanager
def bars_kept_as_read() -> Generator[None]:
    """While active in this thread, music21 leaves every note in its bar."""
    token = _keeps_bars_as_read.set(True)
    try:
        yield
    finally:
        _keeps_bars_as_read.reset(token)

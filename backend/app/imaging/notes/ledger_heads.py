"""Find the note head near a box: by the stems around it and the blobs of ink."""

import itertools
from collections.abc import Iterator
from dataclasses import dataclass
from functools import partial

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from app.imaging.notes.ledger_window import (
    SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES,
    SHORT_LINE_STICKS_OUT_IN_SPACES,
    Head,
    Window,
    bands_of,
)
from app.imaging.notes.note_heads import RowBand, shapes_of
from app.imaging.pixels.page_pixels import InkMask

HEAD_CORE_SIZE_IN_SPACES = 0.4
"""A head holds a solid square of ink this large; stems, lines and flags are thinner."""

BOX_MARGIN_IN_SPACES = 0.3
"""The head's middle and the stem lie at most this far outside the box."""

STEM_MINIMUM_LENGTH_IN_SPACES = 2.0

STEM_MAXIMUM_LENGTH_IN_SPACES = 6.0
"""Longer vertical strokes are bar lines."""

HEAD_TO_STEM_MAXIMUM_GAP_IN_SPACES = 0.4
"""A head touches its stem."""

HEAD_PAST_STEM_MINIMUM_IN_SPACES = 0.15
"""A head stands out at least this far on its side of the stem."""

HEAD_TO_STEM_END_MAXIMUM_IN_SPACES = 0.8
"""A head sits this close to the end of its stem."""

BEAM_REACH_IN_SPACES = 1.7
"""Ink reaching further than this to the left of a stem's end is a beam, not a head."""

HEAD_MAXIMUM_WIDTH_IN_SPACES = 1.35
"""Wider solid ink is more likely a short line or a beam than a head."""

BEAM_LONGEST_RUN_IN_SPACES = 4.0
"""A run of ink longer than this is a staff line, which says nothing about a beam."""

STEM_COLUMN_MINIMUM_SHARE = 0.8
"""Columns next to the longest stroke belong to the stem if they are about as long."""

HEAD_MINIMUM_WIDTH_IN_SPACES = 0.65
"""Solid ink both narrower than this and as flat as a line is no head."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Stem:
    """The note's stem, in window coordinates."""

    left: int
    right: int
    top: int
    bottom: int


def head_of(window: Window) -> Head | None:
    """The head at an end of the note's stem, or the only blob in the box without a stem."""
    size = max(3, round(HEAD_CORE_SIZE_IN_SPACES * window.line_gap))
    stem = _stem_of(window)
    ink = window.ink if stem is None else _without_bare_stem(window=window, stem=stem)
    blobs = [_blob_of(shape) for shape in shapes_of(_solid_ink(ink=ink, size=size))]
    margin = BOX_MARGIN_IN_SPACES * window.line_gap
    box = window.box
    heads = [
        blob
        for blob in blobs
        if box.left - margin <= (blob.left + blob.right) / 2 <= box.right + margin
        and box.top - margin <= blob.rows.center <= box.bottom + margin
    ]
    if stem is None:
        return heads[0] if len(heads) == 1 else None
    for candidates, end_y in _candidates_by_stem_end(window=window, stem=stem, blobs=heads):
        if candidates:
            return _nearest_to(heads=_most_head_like(window=window, blobs=candidates), y=end_y)
    return None


def _candidates_by_stem_end(
    *, window: Window, stem: _Stem, blobs: list[Head]
) -> Iterator[tuple[list[Head], int]]:
    """The blobs that may be the stem's head, with that end of the stem, likeliest first."""
    at_bottom = [blob for blob in blobs if _is_at_height(window=window, blob=blob, y=stem.bottom)]
    at_top = [blob for blob in blobs if _is_at_height(window=window, blob=blob, y=stem.top)]
    right_of_stem = partial(_is_right_of_stem, window=window, stem=stem)
    yield (
        [
            blob
            for blob in at_bottom
            if _is_left_of_stem(window=window, stem=stem, blob=blob)
            and not _is_on_a_beam(window=window, stem=stem, head=blob)
            and not _is_only_a_joint(window=window, blob=blob)
        ],
        stem.bottom,
    )
    yield (
        [
            blob
            for blob in at_top
            if right_of_stem(blob=blob) and not _is_only_a_joint(window=window, blob=blob)
        ],
        stem.top,
    )
    # Some writers put the stem of a note going up on the left of its head.
    thickest_line = SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * window.line_gap
    yield (
        [
            blob
            for blob in at_bottom
            if right_of_stem(blob=blob) and blob.rows.height > thickest_line
        ],
        stem.bottom,
    )


def _most_head_like(*, window: Window, blobs: list[Head]) -> list[Head]:
    """Leave out blobs as wide or as flat as a short line, as long as others remain."""
    widest_head = HEAD_MAXIMUM_WIDTH_IN_SPACES * window.line_gap
    thickest_line = SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * window.line_gap
    narrow = [blob for blob in blobs if blob.right - blob.left + 1 <= widest_head] or blobs
    return [blob for blob in narrow if blob.rows.height > thickest_line] or narrow


def _nearest_to(*, heads: list[Head], y: int) -> Head:
    return min(heads, key=lambda head: abs(head.rows.center - y))


def _without_bare_stem(*, window: Window, stem: _Stem) -> InkMask:
    """The window's ink without the rows of the stem that hold nothing else.

    A thick stem is solid ink too and would otherwise be part of the head. Most rows of a stem
    are bare, so their usual width is the middle one.
    """
    ink = window.ink.copy()
    stem_runs = [
        (row, run)
        for row in range(stem.top, stem.bottom + 1)
        for run in bands_of(tuple(ink[row].tolist()))
        if run.first_row <= stem.right + 1 and run.last_row >= stem.left - 1
    ]
    usual_width = np.median([run.height for _, run in stem_runs]) if stem_runs else 0
    for row, run in stem_runs:
        if run.height <= usual_width:
            ink[row, run.first_row : run.last_row + 1] = False
    return ink


def _solid_ink(*, ink: InkMask, size: int) -> InkMask:
    """The ink covered by some square of ink of the given size."""
    solid = np.zeros_like(ink)
    if ink.shape[0] < size or ink.shape[1] < size:
        return solid
    squares = sliding_window_view(ink, (size, size)).all(axis=(2, 3))
    for row_offset, column_offset in itertools.product(range(size), repeat=2):
        solid[
            row_offset : row_offset + squares.shape[0],
            column_offset : column_offset + squares.shape[1],
        ] |= squares
    return solid


def _blob_of(shape: InkMask) -> Head:
    rows = np.flatnonzero(shape.any(axis=1))
    lefts = [int(np.flatnonzero(shape[row])[0]) for row in rows]
    rights = [int(np.flatnonzero(shape[row])[-1]) for row in rows]
    return Head(
        rows=RowBand(first_row=int(rows[0]), last_row=int(rows[-1])),
        left=round(float(np.median(lefts))),
        right=round(float(np.median(rights))),
    )


def _neighbouring_columns(*, start: int, columns: set[int]) -> list[int]:
    """Return the unbroken run of columns around `start`, in order."""
    run = [start]
    while run[0] - 1 in columns:
        run.insert(0, run[0] - 1)
    while run[-1] + 1 in columns:
        run.append(run[-1] + 1)
    return run


def _stem_of(window: Window) -> _Stem | None:
    """The longest vertical stroke through the box that is not as long as a bar line."""
    margin = round(BOX_MARGIN_IN_SPACES * window.line_gap)
    # Widened by a pixel to each side, so a slightly slanted stem stays in one column.
    widened = window.ink.copy()
    widened[:, 1:] |= window.ink[:, :-1]
    widened[:, :-1] |= window.ink[:, 1:]
    first_column = max(0, window.box.left - margin)
    last_column = min(widened.shape[1], window.box.right + margin)
    strokes = [
        _Stem(left=column, right=column, top=run.first_row, bottom=run.last_row)
        for column in range(first_column, last_column)
        for run in bands_of(tuple(widened[:, column].tolist()))
        if run.first_row < window.box.bottom
        and run.last_row > window.box.top
        and STEM_MINIMUM_LENGTH_IN_SPACES * window.line_gap
        <= run.height
        <= STEM_MAXIMUM_LENGTH_IN_SPACES * window.line_gap
    ]
    if not strokes:
        return None
    longest = max(
        strokes,
        key=lambda stroke: (
            min(stroke.bottom, window.box.bottom) - max(stroke.top, window.box.top),
            stroke.bottom - stroke.top,
        ),
    )
    long_columns = {
        stroke.left
        for stroke in strokes
        if stroke.top < longest.bottom
        and stroke.bottom > longest.top
        and stroke.bottom - stroke.top >= STEM_COLUMN_MINIMUM_SHARE * (longest.bottom - longest.top)
    }
    columns = _neighbouring_columns(start=longest.left, columns=long_columns)
    # Widening added a column on each side.
    left = columns[0] + 1
    return _Stem(
        left=left, right=max(left, columns[-1] - 1), top=longest.top, bottom=longest.bottom
    )


def _is_at_height(*, window: Window, blob: Head, y: int) -> bool:
    reach = HEAD_TO_STEM_END_MAXIMUM_IN_SPACES * window.line_gap
    return blob.rows.first_row - reach <= y <= blob.rows.last_row + reach


def _is_left_of_stem(*, window: Window, stem: _Stem, blob: Head) -> bool:
    """Whether the blob touches the stem and stands out to its left."""
    line_gap = window.line_gap
    return (
        blob.right >= stem.left - HEAD_TO_STEM_MAXIMUM_GAP_IN_SPACES * line_gap
        and blob.left <= stem.left - HEAD_PAST_STEM_MINIMUM_IN_SPACES * line_gap
    )


def _is_right_of_stem(*, window: Window, stem: _Stem, blob: Head) -> bool:
    """Whether the blob touches the stem and stands out to its right."""
    line_gap = window.line_gap
    return (
        blob.left <= stem.right + HEAD_TO_STEM_MAXIMUM_GAP_IN_SPACES * line_gap
        and blob.right >= stem.right + HEAD_PAST_STEM_MINIMUM_IN_SPACES * line_gap
    )


def _is_only_a_joint(*, window: Window, blob: Head) -> bool:
    """Whether the blob is too small for a head: the joint of a stem with a beam or flag."""
    line_gap = window.line_gap
    return (
        blob.rows.height <= SHORT_LINE_MAXIMUM_THICKNESS_IN_SPACES * line_gap
        and blob.right - blob.left + 1 < HEAD_MINIMUM_WIDTH_IN_SPACES * line_gap
    )


def _is_on_a_beam(*, window: Window, stem: _Stem, head: Head) -> bool:
    """Whether ink reaches far to the left of the stem at the blob's height."""
    line_gap = window.line_gap
    margin = round(SHORT_LINE_STICKS_OUT_IN_SPACES * line_gap)
    first_row = max(0, head.rows.first_row - margin)
    for row in range(first_row, min(window.ink.shape[0], head.rows.last_row + margin + 1)):
        for run in bands_of(tuple(window.ink[row].tolist())):
            if (
                run.first_row <= head.left <= run.last_row
                and run.height <= BEAM_LONGEST_RUN_IN_SPACES * line_gap
                and stem.left - run.first_row > BEAM_REACH_IN_SPACES * line_gap
            ):
                return True
    return False

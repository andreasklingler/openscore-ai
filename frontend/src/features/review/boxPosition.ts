import type { CSSProperties } from 'react'

import type { PointedNote } from './pointedNote.ts'

export const CUT_OUT_WIDTH_IN_PIXELS = 320
/** Room for the scrollbar of a box taller than the window. */
const SCROLLBAR_WIDTH_IN_PIXELS = 16
/** The scan, with 8px of padding and 1px of border on each side, and the scrollbar. */
export const BOX_WIDTH_IN_PIXELS = CUT_OUT_WIDTH_IN_PIXELS + 18 + SCROLLBAR_WIDTH_IN_PIXELS
const GAP_IN_PIXELS = 12
/** A box beside the bar starts this far above the note, so the note is level with the scan. */
const RISE_ABOVE_NOTE_IN_PIXELS = 48

/** Where the box starts from: the top in the upper half of the window, else the bottom. */
function verticalPosition({ upper, lower }: { upper: number; lower: number }): CSSProperties {
  const isInUpperHalf = upper < window.innerHeight / 2
  if (isInUpperHalf) {
    return { top: Math.max(upper, GAP_IN_PIXELS) }
  }
  return { bottom: Math.max(window.innerHeight - lower, GAP_IN_PIXELS) }
}

/**
 * The box never covers the note's bar: it goes right of it, else left of it, and where the
 * window is too narrow for both, below or above it. A pinned box holds all the edit controls,
 * so beside the bar it takes the whole height of the window; taller content scrolls.
 */
export function boxPosition({
  note,
  isPinned,
}: {
  note: PointedNote
  isPinned: boolean
}): CSSProperties {
  const { noteRect, barRect } = note
  const rightOfBar = barRect.right + GAP_IN_PIXELS
  const leftOfBar = barRect.left - BOX_WIDTH_IN_PIXELS - GAP_IN_PIXELS
  const fitsRight = rightOfBar + BOX_WIDTH_IN_PIXELS <= window.innerWidth
  const fitsLeft = leftOfBar >= 0
  const wholeHeight = { top: GAP_IN_PIXELS, maxHeight: window.innerHeight - 2 * GAP_IN_PIXELS }
  const levelWithTheNote = verticalPosition({
    upper: noteRect.top - RISE_ABOVE_NOTE_IN_PIXELS,
    lower: noteRect.bottom + RISE_ABOVE_NOTE_IN_PIXELS,
  })
  const besideTheNote = isPinned ? wholeHeight : levelWithTheNote
  if (fitsRight) {
    return { left: rightOfBar, ...besideTheNote }
  }
  if (fitsLeft) {
    return { left: leftOfBar, ...besideTheNote }
  }
  const left = Math.max(Math.min(noteRect.left, window.innerWidth - BOX_WIDTH_IN_PIXELS), 0)
  const isBarInUpperHalf = barRect.bottom < window.innerHeight / 2
  if (isBarInUpperHalf) {
    const top = barRect.bottom + GAP_IN_PIXELS
    return { left, top, maxHeight: window.innerHeight - top - GAP_IN_PIXELS }
  }
  const bottom = window.innerHeight - barRect.top + GAP_IN_PIXELS
  return { left, bottom, maxHeight: window.innerHeight - bottom - GAP_IN_PIXELS }
}

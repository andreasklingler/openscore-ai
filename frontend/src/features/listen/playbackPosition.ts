import type { Playback } from '../../api/playback.ts'
import { lineKey, type Stretch } from './playbackTones.ts'

/** Times are fractions of quarter notes, such as thirds, which do not add up exactly. */
const ROUNDING_QUARTERS = 0.001

function isSoundingAt({ start, length }: { start: number; length: number }, quarter: number) {
  return start <= quarter + ROUNDING_QUARTERS && quarter < start + length - ROUNDING_QUARTERS
}

export function soundingElementIds({
  playback,
  quarter,
}: {
  playback: Playback
  quarter: number
}): string[] {
  const notes = playback.lines.flatMap((line) => line.notes)
  return notes.filter((note) => isSoundingAt(note, quarter)).flatMap((note) => note.element_ids)
}

/** The measure being played at a moment, or `null` before the start and after the end. */
export function measureAt({ playback, quarter }: { playback: Playback; quarter: number }) {
  return playback.measures.find((measure) => isSoundingAt(measure, quarter)) ?? null
}

/** The first playing of the note a written element belongs to, or `null` for a rest. */
export function playedNoteOf({ playback, elementId }: { playback: Playback; elementId: string }) {
  const notes = playback.lines.flatMap((line) => line.notes)
  const playings = notes.filter((note) => note.element_ids.includes(elementId))
  playings.sort((first, second) => first.start - second.start)
  return playings[0] ?? null
}

/** The first playing of the measure with a written element, or `null` for a rest. */
export function measureStretchOf({
  playback,
  elementId,
}: {
  playback: Playback
  elementId: string
}): Stretch | null {
  const note = playedNoteOf({ playback, elementId })
  if (note === null) {
    return null
  }
  const measure = measureAt({ playback, quarter: note.start })
  if (measure === null) {
    return null
  }
  return { fromQuarter: measure.start, untilQuarter: measure.start + measure.length }
}

/**
 * The elements written in one measure that start to sound while it is played, those of the
 * picked voice first.
 */
export function elementIdsOfMeasure({
  playback,
  measureIndex,
  pickedLineKey,
}: {
  playback: Playback
  measureIndex: number
  pickedLineKey: string | null
}): string[] {
  const measure = playback.measures.find((played) => played.measure_index === measureIndex)
  if (measure === undefined) {
    return []
  }
  const pickedLines = playback.lines.filter((line) => lineKey(line) === pickedLineKey)
  const notes = [...pickedLines, ...playback.lines].flatMap((line) => line.notes)
  const notesStartingThere = notes.filter((note) => isSoundingAt(measure, note.start))
  return notesStartingThere.flatMap((note) => note.element_ids.slice(0, 1))
}

import type { Playback } from '../../api/playback.ts'
import { lineKey, type Stretch } from './playbackTones.ts'

/** Times are fractions of quarter notes, such as thirds, which do not add up exactly. */
const ROUNDING_QUARTERS = 0.001

/** A note or bar sounds from its start until just before its end. */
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

/** The first playing of the measure a note or rest is written in. */
export function measureStretchOf({
  playback,
  elementId,
}: {
  playback: Playback
  elementId: string
}): Stretch | null {
  const measureIndex = playback.measure_element_ids.findIndex((ids) => ids.includes(elementId))
  const measure = playback.measures.find((played) => played.measure_index === measureIndex)
  if (measure === undefined) {
    return null
  }
  return { fromQuarter: measure.start, untilQuarter: measure.start + measure.length }
}

/** The notes and rests written in one measure, those of the picked voice first. */
export function elementIdsOfMeasure({
  playback,
  measureIndex,
  pickedLineKey,
}: {
  playback: Playback
  measureIndex: number
  pickedLineKey: string | null
}): string[] {
  const writtenThere = playback.measure_element_ids[measureIndex] ?? []
  const pickedNotes = playback.lines.find((line) => lineKey(line) === pickedLineKey)?.notes ?? []
  const pickedIds = new Set(pickedNotes.flatMap((note) => note.element_ids))
  const ofPickedVoice = writtenThere.filter((elementId) => pickedIds.has(elementId))
  const ofOtherVoices = writtenThere.filter((elementId) => !pickedIds.has(elementId))
  return [...ofPickedVoice, ...ofOtherVoices]
}

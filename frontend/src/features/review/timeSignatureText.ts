import type { TimeSignature } from '../../api/noteSigns.ts'

/** As `ALLOWED_BEAT_UNITS` of the backend. */
const ALLOWED_BEAT_UNITS = [1, 2, 4, 8, 16, 32, 64]
const MAXIMUM_BEATS = 64
const TIME_SIGNATURE_PATTERN = /^\s*(\d+)\s*\/\s*(\d+)\s*$/

export function timeSignatureText(timeSignature: TimeSignature | null): string {
  return timeSignature === null ? '' : `${timeSignature.beats}/${timeSignature.beat_unit}`
}

/** `3/4` as a time signature; null for anything else. */
export function parseTimeSignature(typed: string): TimeSignature | null {
  const match = TIME_SIGNATURE_PATTERN.exec(typed)
  if (match === null) {
    return null
  }
  const beats = Number(match[1])
  const beatUnit = Number(match[2])
  const isPossible = beats >= 1 && beats <= MAXIMUM_BEATS && ALLOWED_BEAT_UNITS.includes(beatUnit)
  return isPossible ? { beats, beat_unit: beatUnit } : null
}

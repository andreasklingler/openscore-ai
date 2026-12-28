/** What a key does to a note or rest, and how a reading is written out. */
import type { NotePlace, NoteReading } from '../../api/review.ts'

type PitchedReading = Extract<NoteReading, { kind: 'note' }>
type Pitch = PitchedReading['pitch']
type NoteValue = NoteReading['duration']['note_value']

const STEPS = ['C', 'D', 'E', 'F', 'G', 'A', 'B'] as const
const HIGHEST_OCTAVE = 9
const HIGHEST_DOT_COUNT = 2

const STAFF_STEPS_BY_KEY: Readonly<Record<string, number>> = { ArrowUp: 1, ArrowDown: -1 }
const ALTERATIONS_BY_KEY: Readonly<Record<string, number>> = { '#': 1, b: -1, n: 0 }
const NOTE_VALUES_BY_KEY: Readonly<Record<string, NoteValue>> = {
  '1': 'whole',
  '2': 'half',
  '4': 'quarter',
  '8': 'eighth',
  '6': 'sixteenth',
  '3': 'thirty_second',
}
const ALTERATION_SIGNS: Readonly<Record<number, string>> = {
  [-2]: '𝄫',
  [-1]: '♭',
  0: '',
  1: '♯',
  2: '𝄪',
}

/** A new note takes the accidental set earlier in the bar, else the one of the key. */
function alterationInForce({
  place,
  step,
  octave,
}: {
  place: NotePlace
  step: Pitch['step']
  octave: number
}): number {
  const earlier = place.accidentals_before.find(
    (accidental) => accidental.step === step && accidental.octave === octave,
  )
  return earlier?.alteration ?? place.key_alterations[step] ?? 0
}

function pitchOneStaffStepAway({
  place,
  pitch,
  direction,
}: {
  place: NotePlace
  pitch: Pitch
  direction: number
}): Pitch {
  const position = pitch.octave * STEPS.length + STEPS.indexOf(pitch.step) + direction
  const octave = Math.floor(position / STEPS.length)
  const step = STEPS[position - octave * STEPS.length]
  if (step === undefined || octave < 0 || octave > HIGHEST_OCTAVE) {
    return pitch
  }
  return { step, octave, alteration: alterationInForce({ place, step, octave }) }
}

function withNewPitch({
  place,
  reading,
  key,
}: {
  place: NotePlace
  reading: PitchedReading
  key: string
}): NoteReading | null {
  const direction = STAFF_STEPS_BY_KEY[key]
  if (direction !== undefined) {
    const pitch = pitchOneStaffStepAway({ place, pitch: reading.pitch, direction })
    return { ...reading, pitch }
  }
  const alteration = ALTERATIONS_BY_KEY[key]
  if (alteration !== undefined) {
    return { ...reading, pitch: { ...reading.pitch, alteration } }
  }
  return null
}

function withNewLength({
  reading,
  key,
}: {
  reading: NoteReading
  key: string
}): NoteReading | null {
  const noteValue = NOTE_VALUES_BY_KEY[key]
  const isDotKey = key === '.'
  if (noteValue === undefined && !isDotKey) {
    return null
  }
  const dots = isDotKey ? (reading.duration.dots + 1) % (HIGHEST_DOT_COUNT + 1) : 0
  const duration = {
    ...reading.duration,
    note_value: noteValue ?? reading.duration.note_value,
    dots,
  }
  if (reading.kind === 'rest') {
    return { ...reading, duration, is_full_measure: false }
  }
  return { ...reading, duration }
}

/** The reading after pressing `key` on a note; null for a key that changes nothing. */
export function editedReading({
  place,
  reading,
  key,
}: {
  place: NotePlace
  reading: NoteReading
  key: string
}): NoteReading | null {
  const repitched = reading.kind === 'note' ? withNewPitch({ place, reading, key }) : null
  return repitched ?? withNewLength({ reading, key })
}

/** A reading in words, such as "F♯4, quarter, 1 dot". */
export function describeReading(reading: NoteReading): string {
  const { note_value: noteValue, dots } = reading.duration
  const length = noteValue.replaceAll('_', '-')
  const dotWords = dots === 0 ? '' : `, ${dots} ${dots === 1 ? 'dot' : 'dots'}`
  if (reading.kind === 'rest') {
    return `Rest, ${length}${dotWords}`
  }
  const { step, alteration, octave } = reading.pitch
  return `${step}${ALTERATION_SIGNS[alteration] ?? ''}${octave}, ${length}${dotWords}`
}

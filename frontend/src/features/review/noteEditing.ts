/** What a key does to a note or rest, and how a reading is written out. */
import type { NotePlace, NoteReading } from '../../api/review.ts'
import { type CurrentNote, isTied, type KeyEffect } from './currentNote.ts'
import { effectOfRemoveOrInsertKey, isRemoveOrInsertKey } from './noteRemoveAndInsert.ts'
import { effectOfRestOrTieKey, isRestOrTieKey } from './noteRestAndTie.ts'

type PitchedReading = Extract<NoteReading, { kind: 'note' }>
type Pitch = PitchedReading['pitch']
type NoteValue = NoteReading['duration']['note_value']

const STEPS = ['C', 'D', 'E', 'F', 'G', 'A', 'B'] as const
const HIGHEST_OCTAVE = 9
const DOT_CHOICES = 3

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
const DOT_KEY = '.'
const ALTERATION_SIGNS: Readonly<Record<number, string>> = {
  [-2]: '𝄫',
  [-1]: '♭',
  0: '',
  1: '♯',
  2: '𝄪',
}

function isPitchKey(key: string): boolean {
  return key in STAFF_STEPS_BY_KEY || key in ALTERATIONS_BY_KEY
}

function isLengthKey(key: string): boolean {
  return key in NOTE_VALUES_BY_KEY || key === DOT_KEY
}

/** Whether an open note takes the key, even where it changes nothing. */
export function isNoteKey(key: string): boolean {
  const isShapeKey = isRestOrTieKey(key) || isRemoveOrInsertKey(key)
  return isPitchKey(key) || isLengthKey(key) || isShapeKey
}

/**
 * An accidental holds for its step and octave on its staff until the bar ends; without one the
 * key decides.
 */
function alterationInForce({
  note,
  allNotes,
  pitch,
}: {
  note: NotePlace
  allNotes: readonly CurrentNote[]
  pitch: Pick<Pitch, 'step' | 'octave'>
}): number {
  let alteration = note.key_alterations[pitch.step] ?? 0
  const notesInTimeOrder = allNotes.toSorted(
    (first, second) => first.place.onset - second.place.onset,
  )
  for (const { place, reading } of notesInTimeOrder) {
    const isEarlierOnTheStaff = place.staff_bar_id === note.staff_bar_id && place.onset < note.onset
    const passesOnItsAccidental = isEarlierOnTheStaff && !place.is_tied_over_bar_line
    const isNoteOnThisLine = reading.kind === 'note' && isOnLine(reading.pitch, pitch)
    if (passesOnItsAccidental && isNoteOnThisLine) {
      alteration = reading.pitch.alteration
    }
  }
  return alteration
}

function isOnLine(pitch: Pitch, line: Pick<Pitch, 'step' | 'octave'>): boolean {
  return pitch.step === line.step && pitch.octave === line.octave
}

/** The step and octave one staff step away; null beyond what can be written. */
function neighbouringLine({ pitch, direction }: { pitch: Pitch; direction: number }) {
  const position = pitch.octave * STEPS.length + STEPS.indexOf(pitch.step) + direction
  const octave = Math.floor(position / STEPS.length)
  const step = STEPS[position - octave * STEPS.length]
  const isWritableOctave = octave >= 0 && octave <= HIGHEST_OCTAVE
  if (step === undefined || !isWritableOctave) {
    return null
  }
  return { step, octave }
}

function withNewPitch({
  note,
  allNotes,
  key,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
  key: string
}): NoteReading {
  const { place, reading } = note
  if (reading.kind !== 'note') {
    return reading
  }
  const alteration = ALTERATIONS_BY_KEY[key]
  if (alteration !== undefined) {
    return { ...reading, pitch: { ...reading.pitch, alteration } }
  }
  const direction = STAFF_STEPS_BY_KEY[key] ?? 0
  const line = neighbouringLine({ pitch: reading.pitch, direction })
  if (line === null) {
    return reading
  }
  const inForce = alterationInForce({ note: place, allNotes, pitch: line })
  return { ...reading, pitch: { ...line, alteration: inForce } }
}

function withDuration({
  reading,
  duration,
}: {
  reading: NoteReading
  duration: NoteReading['duration']
}): NoteReading {
  if (reading.kind === 'rest') {
    return { ...reading, duration, is_full_measure: false }
  }
  return { ...reading, duration }
}

/** The dot key goes through none, one and two dots; a new note value starts without dots. */
function withNewLength({ reading, key }: { reading: NoteReading; key: string }): NoteReading {
  if (key === DOT_KEY) {
    const dots = (reading.duration.dots + 1) % DOT_CHOICES
    return withDuration({ reading, duration: { ...reading.duration, dots } })
  }
  const noteValue = NOTE_VALUES_BY_KEY[key]
  if (noteValue === undefined || noteValue === reading.duration.note_value) {
    return reading
  }
  const duration = { ...reading.duration, note_value: noteValue, dots: 0 }
  return withDuration({ reading, duration })
}

/** What pressing `key` does to the open note; null if it does nothing. */
export function effectOfKey({
  note,
  allNotes,
  key,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
  key: string
}): KeyEffect | null {
  if (isRemoveOrInsertKey(key)) {
    return effectOfRemoveOrInsertKey({ note, allNotes, key })
  }
  if (isRestOrTieKey(key)) {
    return effectOfRestOrTieKey({ note, allNotes, key })
  }
  if (isPitchKey(key) && isTied({ note, allNotes })) {
    return { kind: 'refused', message: 'Tied notes cannot change pitch yet.' }
  }
  if (isLengthKey(key) && note.place.is_in_chord) {
    return { kind: 'refused', message: 'The length of a chord cannot be changed yet.' }
  }
  const reading = isPitchKey(key)
    ? withNewPitch({ note, allNotes, key })
    : withNewLength({ reading: note.reading, key })
  const isUnchanged = JSON.stringify(reading) === JSON.stringify(note.reading)
  return isUnchanged ? null : { kind: 'changed', reading }
}

function describeDots(dots: number): string {
  if (dots === 0) {
    return ''
  }
  if (dots === 1) {
    return ', 1 dot'
  }
  return `, ${dots} dots`
}

/** A reading in words, such as "F♯4, quarter, 1 dot". */
export function describeReading(reading: NoteReading): string {
  const { note_value: noteValue, dots } = reading.duration
  const length = `${noteValue.replaceAll('_', '-')}${describeDots(dots)}`
  if (reading.kind === 'rest') {
    return `Rest, ${length}`
  }
  const { step, alteration, octave } = reading.pitch
  const tie = reading.tied_to_next ? ', tied to the next' : ''
  return `${step}${ALTERATION_SIGNS[alteration] ?? ''}${octave}, ${length}${tie}`
}

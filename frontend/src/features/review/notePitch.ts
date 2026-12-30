/**
 * The keys that set the pitch, as in MuseScore: A to G, Up and Down (with Ctrl an octave) and
 * `-`, `=`, `+` for flat, natural and sharp.
 */
import type { NotePlace, NoteReading } from '../../api/review.ts'
import { changeOf, type CurrentNote, isTied, type KeyEffect, voiceOf } from './currentNote.ts'

type Pitch = Extract<NoteReading, { kind: 'note' }>['pitch']
/** A line or space of the staff, without accidental. */
type Line = Pick<Pitch, 'step' | 'octave'>

const STEPS = ['C', 'D', 'E', 'F', 'G', 'A', 'B'] as const
const HIGHEST_OCTAVE = 9

const STAFF_STEPS_BY_KEY: Readonly<Record<string, number>> = { ArrowUp: 1, ArrowDown: -1 }
const OCTAVES_BY_KEY: Readonly<Record<string, number>> = {
  'Ctrl+ArrowUp': 1,
  'Ctrl+ArrowDown': -1,
}
const ALTERATIONS_BY_KEY: Readonly<Record<string, number>> = { '+': 1, '-': -1, '=': 0 }
const STEPS_BY_LETTER: Readonly<Record<string, Line['step']>> = {
  a: 'A',
  b: 'B',
  c: 'C',
  d: 'D',
  e: 'E',
  f: 'F',
  g: 'G',
}

export function isPitchKey(key: string): boolean {
  const movesTheNote = key in STAFF_STEPS_BY_KEY || key in OCTAVES_BY_KEY
  return movesTheNote || key in ALTERATIONS_BY_KEY || key in STEPS_BY_LETTER
}

/**
 * An accidental holds for its step and octave on its staff until the bar ends; without one the
 * key decides.
 */
function alterationInForce({
  note,
  allNotes,
  line,
}: {
  note: NotePlace
  allNotes: readonly CurrentNote[]
  line: Line
}): number {
  let alteration = note.key_alterations[line.step] ?? 0
  const notesInTimeOrder = allNotes.toSorted(
    (first, second) => first.place.onset - second.place.onset,
  )
  for (const { place, reading } of notesInTimeOrder) {
    const isEarlierOnTheStaff = place.staff_bar_id === note.staff_bar_id && place.onset < note.onset
    const passesOnItsAccidental = isEarlierOnTheStaff && !place.is_tied_over_bar_line
    const isNoteOnThisLine = reading.kind === 'note' && isOnLine(reading.pitch, line)
    if (passesOnItsAccidental && isNoteOnThisLine) {
      alteration = reading.pitch.alteration
    }
  }
  return alteration
}

function isOnLine(pitch: Pitch, line: Line): boolean {
  return pitch.step === line.step && pitch.octave === line.octave
}

/** How many staff steps the line is above the lowest C that can be written. */
function heightOf(line: Line): number {
  return line.octave * STEPS.length + STEPS.indexOf(line.step)
}

/** The line at this height; null beyond what can be written. */
function lineAt(height: number): Line | null {
  const octave = Math.floor(height / STEPS.length)
  const step = STEPS[height - octave * STEPS.length]
  const isWritableOctave = octave >= 0 && octave <= HIGHEST_OCTAVE
  if (step === undefined || !isWritableOctave) {
    return null
  }
  return { step, octave }
}

/** The line with this step that is nearest to `pitch`; null beyond what can be written. */
function nearestLine({ step, pitch }: { step: Line['step']; pitch: Pitch }): Line | null {
  const stepsUp = (STEPS.indexOf(step) - STEPS.indexOf(pitch.step) + STEPS.length) % STEPS.length
  const isShorterUp = stepsUp <= STEPS.length / 2
  const distance = isShorterUp ? stepsUp : stepsUp - STEPS.length
  return lineAt(heightOf(pitch) + distance)
}

/** The note on `line`, with the accidental the bar and the key give it there. */
function changeToLine({
  note,
  allNotes,
  line,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
  line: Line | null
}): KeyEffect | null {
  if (line === null) {
    return null
  }
  const alteration = alterationInForce({ note: note.place, allNotes, line })
  const pitch = { ...line, alteration }
  const { reading } = note
  if (reading.kind === 'note') {
    return changeOf({ note, reading: { ...reading, pitch } })
  }
  const { duration } = reading
  return { kind: 'changed', reading: { kind: 'note', pitch, duration, tied_to_next: false } }
}

/** The pitch of the note before a rest in its voice, else of the one after it. */
function pitchNear({
  rest,
  allNotes,
}: {
  rest: CurrentNote
  allNotes: readonly CurrentNote[]
}): Pitch | null {
  const voice = voiceOf(rest.place.element_id)
  const ofVoice = allNotes.filter((other) => voiceOf(other.place.element_id) === voice)
  const position = ofVoice.findIndex((other) => other.place.element_id === rest.place.element_id)
  const nearestFirst = [...ofVoice.slice(0, position).toReversed(), ...ofVoice.slice(position + 1)]
  const neighbour = nearestFirst.find((other) => other.reading.kind === 'note')
  return neighbour?.reading.kind === 'note' ? neighbour.reading.pitch : null
}

/** A letter turns a rest into that note, in the octave nearest to the notes around it. */
function noteInPlaceOfRest({
  note,
  allNotes,
  key,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
  key: string
}): KeyEffect | null {
  const step = STEPS_BY_LETTER[key]
  if (step === undefined) {
    return null
  }
  const pitch = pitchNear({ rest: note, allNotes })
  if (pitch === null) {
    return { kind: 'refused', message: 'There is no note nearby to take the octave from.' }
  }
  return changeToLine({ note, allNotes, line: nearestLine({ step, pitch }) })
}

/** As in MuseScore, an octave up or down keeps the accidental. */
function changeOctave({ note, key }: { note: CurrentNote; key: string }): KeyEffect | null {
  const { reading } = note
  if (reading.kind !== 'note') {
    return null
  }
  const octave = reading.pitch.octave + (OCTAVES_BY_KEY[key] ?? 0)
  if (lineAt(heightOf({ step: reading.pitch.step, octave })) === null) {
    return null
  }
  return changeOf({ note, reading: { ...reading, pitch: { ...reading.pitch, octave } } })
}

export function effectOfPitchKey({
  note,
  allNotes,
  key,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
  key: string
}): KeyEffect | null {
  if (isTied({ note, allNotes })) {
    return { kind: 'refused', message: 'Tied notes cannot change pitch yet.' }
  }
  const { reading } = note
  if (reading.kind === 'rest') {
    return noteInPlaceOfRest({ note, allNotes, key })
  }
  const alteration = ALTERATIONS_BY_KEY[key]
  if (alteration !== undefined) {
    return changeOf({ note, reading: { ...reading, pitch: { ...reading.pitch, alteration } } })
  }
  if (key in OCTAVES_BY_KEY) {
    return changeOctave({ note, key })
  }
  const step = STEPS_BY_LETTER[key]
  const line =
    step === undefined
      ? lineAt(heightOf(reading.pitch) + (STAFF_STEPS_BY_KEY[key] ?? 0))
      : nearestLine({ step, pitch: reading.pitch })
  return changeToLine({ note, allNotes, line })
}

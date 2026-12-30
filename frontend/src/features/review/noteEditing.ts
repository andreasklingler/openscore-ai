/** What a key does to a note or rest, and how a reading is written out. */
import type { NoteReading } from '../../api/review.ts'
import { changeOf, type CurrentNote, type KeyEffect } from './currentNote.ts'
import { effectOfPitchKey, isPitchKey } from './notePitch.ts'
import { effectOfRemoveOrInsertKey, isRemoveOrInsertKey } from './noteRemoveAndInsert.ts'
import { effectOfRestOrTieKey, isRestOrTieKey } from './noteRestAndTie.ts'

type NoteValue = NoteReading['duration']['note_value']

const DOT_CHOICES = 3

const NOTE_VALUES_BY_KEY: Readonly<Record<string, NoteValue>> = {
  '1': 'sixty_fourth',
  '2': 'thirty_second',
  '3': 'sixteenth',
  '4': 'eighth',
  '5': 'quarter',
  '6': 'half',
  '7': 'whole',
}
const DOT_KEY = '.'
/** In MuseScore these add a note to a chord. */
const CHORD_NOTE_KEY = /^Shift\+[A-G]$/

function isLengthKey(key: string): boolean {
  return key in NOTE_VALUES_BY_KEY || key === DOT_KEY
}

/** Whether an open note takes the key, even where it changes nothing. */
export function isNoteKey(key: string): boolean {
  const isShapeKey = isRestOrTieKey(key) || isRemoveOrInsertKey(key)
  return isPitchKey(key) || isLengthKey(key) || isShapeKey || CHORD_NOTE_KEY.test(key)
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
  if (CHORD_NOTE_KEY.test(key)) {
    return { kind: 'refused', message: 'Adding a note to a chord is not possible yet.' }
  }
  if (isRemoveOrInsertKey(key)) {
    return effectOfRemoveOrInsertKey({ note, allNotes, key })
  }
  if (isRestOrTieKey(key)) {
    return effectOfRestOrTieKey({ note, allNotes, key })
  }
  if (isPitchKey(key)) {
    return effectOfPitchKey({ note, allNotes, key })
  }
  if (isLengthKey(key) && note.place.is_in_chord) {
    return { kind: 'refused', message: 'The length of a chord cannot be changed yet.' }
  }
  const reading = withNewLength({ reading: note.reading, key })
  return changeOf({ note, reading })
}

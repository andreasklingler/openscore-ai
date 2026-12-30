/** What Shift+A to Shift+G do: add that note above the open one, as in MuseScore. */
import { type CurrentNote, type KeyEffect } from './currentNote.ts'
import { alterationInForce } from './notePitch.ts'

const CHORD_NOTE_KEY = /^Shift\+[A-G]$/
const STEPS = ['C', 'D', 'E', 'F', 'G', 'A', 'B'] as const
const HIGHEST_OCTAVE = 9

export function isChordNoteKey(key: string): boolean {
  return CHORD_NOTE_KEY.test(key)
}

export function effectOfChordNoteKey({
  note,
  allNotes,
  key,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
  key: string
}): KeyEffect {
  const { reading } = note
  const step = STEPS.find((each) => key.endsWith(each))
  if (reading.kind === 'rest' || step === undefined) {
    return { kind: 'refused', message: 'A note can only join a note, not a rest.' }
  }
  // The nearest such step above; the same letter adds the octave.
  const isAbove = STEPS.indexOf(step) > STEPS.indexOf(reading.pitch.step)
  const octave = reading.pitch.octave + (isAbove ? 0 : 1)
  if (octave > HIGHEST_OCTAVE) {
    return { kind: 'refused', message: 'There is no higher note.' }
  }
  const line = { step, octave }
  const alteration = alterationInForce({ note: note.place, allNotes, line })
  return { kind: 'chord_note', pitch: { ...line, alteration } }
}

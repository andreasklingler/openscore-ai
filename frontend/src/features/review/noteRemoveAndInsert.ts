/** What Shift+Delete (remove from the bar) and I (insert a note after this one) do to the open note. */
import { type CurrentNote, isTied, type KeyEffect } from './currentNote.ts'

const REMOVE_KEY = 'Shift+Delete'
const INSERT_KEY = 'i'

export function isRemoveOrInsertKey(key: string): boolean {
  return key === REMOVE_KEY || key.toLowerCase() === INSERT_KEY
}

/** A note of a chord or a tie stays where it is. */
function removal({
  note,
  allNotes,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
}): KeyEffect {
  if (note.place.is_in_chord) {
    return { kind: 'refused', message: 'Notes of a chord cannot be removed yet.' }
  }
  if (isTied({ note, allNotes })) {
    return { kind: 'refused', message: 'Remove the tie first (T on its first note).' }
  }
  return { kind: 'removed' }
}

/** The new note starts as a copy of this one, without its tie; a tie is not split. */
function insertion({ note }: { note: CurrentNote }): KeyEffect {
  const { reading } = note
  if (reading.kind === 'rest') {
    return { kind: 'inserted', content: { ...reading, is_full_measure: false } }
  }
  if (reading.tied_to_next) {
    return { kind: 'refused', message: 'Remove the tie first (T on its first note).' }
  }
  return { kind: 'inserted', content: reading }
}

export function effectOfRemoveOrInsertKey({
  note,
  allNotes,
  key,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
  key: string
}): KeyEffect {
  return key === REMOVE_KEY ? removal({ note, allNotes }) : insertion({ note })
}

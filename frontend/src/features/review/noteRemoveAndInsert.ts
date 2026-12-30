/** What Shift+Delete (remove from the bar) and I (insert a note after this one) do to the open note. */
import type { CurrentNote, KeyEffect } from './currentNote.ts'

const REMOVE_KEY = 'Shift+Delete'
const INSERT_KEY = 'i'

export function isRemoveOrInsertKey(key: string): boolean {
  return key === REMOVE_KEY || key.toLowerCase() === INSERT_KEY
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

/** Ties into a removed note go with it, and of a chord only the one note goes. */
export function effectOfRemoveOrInsertKey({
  note,
  key,
}: {
  note: CurrentNote
  key: string
}): KeyEffect {
  return key === REMOVE_KEY ? { kind: 'removed' } : insertion({ note })
}

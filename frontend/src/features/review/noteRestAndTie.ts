/** What 0 or Delete (note to rest) and T (tie to the next note) do to the open note. */
import { type CurrentNote, isSamePitch, isTied, type KeyEffect } from './currentNote.ts'

/** As in MuseScore, where deleting a note leaves a rest. */
const REST_KEYS: ReadonlySet<string> = new Set(['0', 'Delete'])
const TIE_KEY = 't'

export function isRestOrTieKey(key: string): boolean {
  return REST_KEYS.has(key) || key.toLowerCase() === TIE_KEY
}

/** A note becomes a rest, unless it is in a chord or tied; a rest stays. */
function restInPlaceOfNote({
  note,
  allNotes,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
}): KeyEffect | null {
  if (note.reading.kind === 'rest') {
    return null
  }
  if (note.place.is_in_chord) {
    return { kind: 'refused', message: 'One note of a chord cannot become a rest.' }
  }
  if (isTied({ note, allNotes })) {
    return { kind: 'refused', message: 'Remove the tie first (T on its first note).' }
  }
  const { duration } = note.reading
  return { kind: 'changed', reading: { kind: 'rest', duration, is_full_measure: false } }
}

/** T removes the tie to the next note, or adds one if the next note has the same pitch. */
function toggledTie({
  note,
  allNotes,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
}): KeyEffect {
  const { reading } = note
  if (reading.kind !== 'note') {
    return { kind: 'refused', message: 'A rest cannot be tied.' }
  }
  if (reading.tied_to_next) {
    return { kind: 'changed', reading: { ...reading, tied_to_next: false } }
  }
  const following = allNotes.filter((other) =>
    note.place.next_element_ids.includes(other.place.element_id),
  )
  const hasSameNext = following.some(
    (next) => next.reading.kind === 'note' && isSamePitch(next.reading.pitch, reading.pitch),
  )
  if (!hasSameNext) {
    return { kind: 'refused', message: 'The next note is not the same, so they cannot be tied.' }
  }
  return { kind: 'changed', reading: { ...reading, tied_to_next: true } }
}

export function effectOfRestOrTieKey({
  note,
  allNotes,
  key,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
  key: string
}): KeyEffect | null {
  const isTie = key.toLowerCase() === TIE_KEY
  return isTie ? toggledTie({ note, allNotes }) : restInPlaceOfNote({ note, allNotes })
}

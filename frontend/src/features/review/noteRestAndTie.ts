/** What R (note or rest) and T (tie to the next note) do to the open note. */
import { type CurrentNote, isSamePitch, isTied, type KeyEffect } from './currentNote.ts'

const REST_KEY = 'r'
const TIE_KEY = 't'

export function isRestOrTieKey(key: string): boolean {
  return key.toLowerCase() === REST_KEY || key.toLowerCase() === TIE_KEY
}

/** The part and voice of an element id such as `P1-pg1-m1-v2-e3`. */
function voiceOf(elementId: string): string {
  const [part, , , voice] = elementId.split('-')
  return `${part}-${voice}`
}

/** The notes and rests of the same voice, in the order they sound. */
function notesOfVoice({ note, allNotes }: { note: CurrentNote; allNotes: readonly CurrentNote[] }) {
  const voice = voiceOf(note.place.element_id)
  const ofVoice = allNotes.filter((other) => voiceOf(other.place.element_id) === voice)
  const position = ofVoice.findIndex((other) => other.place.element_id === note.place.element_id)
  return { earlier: ofVoice.slice(0, position), later: ofVoice.slice(position + 1) }
}

/** A rest becomes the pitch of the note before it in its voice, else of the one after it. */
function noteInPlaceOfRest({
  note,
  allNotes,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
}): KeyEffect {
  const { earlier, later } = notesOfVoice({ note, allNotes })
  const neighbour = [...earlier.toReversed(), ...later].find(
    (other) => other.reading.kind === 'note',
  )
  if (neighbour?.reading.kind !== 'note') {
    return { kind: 'refused', message: 'There is no note nearby to take the pitch from.' }
  }
  const { pitch } = neighbour.reading
  const { duration } = note.reading
  return { kind: 'changed', reading: { kind: 'note', pitch, duration, tied_to_next: false } }
}

/** A note and a rest swap, unless the note is in a chord or tied. */
function restOrNote({
  note,
  allNotes,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
}): KeyEffect {
  if (note.place.is_in_chord) {
    return { kind: 'refused', message: 'One note of a chord cannot become a rest.' }
  }
  if (isTied({ note, allNotes })) {
    return { kind: 'refused', message: 'Remove the tie first (T on its first note).' }
  }
  if (note.reading.kind === 'rest') {
    return noteInPlaceOfRest({ note, allNotes })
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
}): KeyEffect {
  const isTie = key.toLowerCase() === TIE_KEY
  return isTie ? toggledTie({ note, allNotes }) : restOrNote({ note, allNotes })
}

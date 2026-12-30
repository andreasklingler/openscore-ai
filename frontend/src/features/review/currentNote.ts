import type { NotePlace, NoteReading } from '../../api/review.ts'

/** A note or rest and what it says now, saved or not. */
export type CurrentNote = {
  place: NotePlace
  reading: NoteReading
}

export type KeyEffect =
  | { kind: 'changed'; reading: NoteReading }
  | { kind: 'removed' }
  /** A new note or rest follows the open one. */
  | { kind: 'inserted'; content: NoteReading }
  | { kind: 'refused'; message: string }
  /** A note joins the open one. */
  | { kind: 'chord_note'; pitch: Extract<NoteReading, { kind: 'note' }>['pitch'] }

/** The change to `reading`; null if the note already says it. */
export function changeOf({
  note,
  reading,
}: {
  note: CurrentNote
  reading: NoteReading
}): KeyEffect | null {
  const isUnchanged = JSON.stringify(reading) === JSON.stringify(note.reading)
  return isUnchanged ? null : { kind: 'changed', reading }
}

/** The part and voice of an element id such as `P1-pg1-m1-v2-e3`. */
export function voiceOf(elementId: string): string {
  const [part, , , voice] = elementId.split('-')
  return `${part}-${voice}`
}

type PitchReading = Extract<NoteReading, { kind: 'note' }>['pitch']

export function isSamePitch(first: PitchReading, second: PitchReading): boolean {
  const isSameLine = first.step === second.step && first.octave === second.octave
  return isSameLine && first.alteration === second.alteration
}

function isTiedInto({ target, from }: { target: CurrentNote; from: CurrentNote }): boolean {
  const isNext = from.place.next_element_ids.includes(target.place.element_id)
  if (!isNext || from.reading.kind !== 'note' || target.reading.kind !== 'note') {
    return false
  }
  return from.reading.tied_to_next && isSamePitch(from.reading.pitch, target.reading.pitch)
}

/**
 * A tie starts or ends on the note. The places learn of a new tie only once it is saved, so
 * the readings are asked too.
 */
export function isTied({
  note,
  allNotes,
}: {
  note: CurrentNote
  allNotes: readonly CurrentNote[]
}): boolean {
  const startsATie = note.reading.kind === 'note' && note.reading.tied_to_next
  const endsATie = allNotes.some((from) => isTiedInto({ target: note, from }))
  return note.place.is_tied || startsATie || endsATie
}

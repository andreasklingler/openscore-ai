import type { NotePlace, NoteReading } from '../../api/review.ts'

/** A note or rest and what it says now, saved or not. */
export type CurrentNote = {
  place: NotePlace
  reading: NoteReading
}

export type KeyEffect =
  { kind: 'changed'; reading: NoteReading } | { kind: 'refused'; message: string }

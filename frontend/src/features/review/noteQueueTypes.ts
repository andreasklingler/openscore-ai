/** What the queue of changes is given and tells. */
import type { NoteCorrection, NoteReading } from '../../api/review.ts'

export const RETRY_DELAY_MILLISECONDS = 2000
export const NOT_SAVED_NOTICE = 'Not saved yet. It is sent again.'

export type UnsavedChange = {
  expected: NoteReading
  replacement: NoteReading
  /** How often the server refused it as out of date. */
  conflictCount?: number
}

export type NoteSaveQueueEvents = {
  send: (correction: Omit<NoteCorrection, 'jobId'>) => Promise<void>
  /** The score version of the review as last loaded. */
  loadedVersion: () => number
  /** Load the review again and return its score version. */
  reload: () => Promise<number>
  /** What the note says on that score version; undefined if it is gone. */
  currentReading: (note: { elementId: string; version: number }) => Promise<NoteReading | undefined>
  /** A change did not reach the server; it is kept and sent again. */
  onUnreachable: () => void
  onSaved: (saved: { elementId: string; replacement: NoteReading; version: number }) => void
  /** The server refused the change; it is given up. */
  onRefused: (refused: { elementId: string; message: string }) => void
  onBusyChange: (isBusy: boolean) => void
}

/** Something else that must happen between two changes, such as an undo or a removal. */
export type QueueStep = {
  /** False if the server refused it. */
  run: () => Promise<boolean>
  /** An undo asked for after a refused change would take back an older one instead. */
  isDroppedOnRefusal: boolean
}

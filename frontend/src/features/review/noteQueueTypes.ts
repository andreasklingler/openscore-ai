/** What the queue of changes is given and tells. */
import type { BarAction } from '../../api/barChanges.ts'
import type { Articulation } from '../../api/noteShapes.ts'
import type { Dynamic, RepeatSigns, SpannerKind, TimeSignature } from '../../api/noteSigns.ts'
import type { NoteCorrection, NotePlace, NoteReading } from '../../api/review.ts'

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

export type SpannerAction = {
  place: NotePlace
  /** All notes of the score, to find the ones that follow. */
  places: readonly NotePlace[]
  /** A kind is put on or taken off; `longer` and `shorter` move the ends of those there. */
  action: SpannerKind | 'longer' | 'shorter'
}

/** What the drawn score can do with the user's changes. */
export type NoteCorrections = {
  /** What a note says after the user's changes, saved or not. */
  readingOf: (place: NotePlace) => NoteReading
  /** Whether the open note took the key. */
  pressKey: (input: { place: NotePlace; places: readonly NotePlace[]; key: string }) => boolean
  /** "It is right": keep the note as read and close these issues about it. */
  confirm: (input: { place: NotePlace; issueIds: readonly string[] }) => void
  /** Keep what was written and mark it as a mistake of the sheet. */
  markAsSheetMistake: (place: NotePlace) => void
  /** Asked for and not taken back or refused: the tick shows at once and stays. */
  isBeingMarked: (elementId: string) => boolean
  /** A verse's syllable with its hyphens, saved or not. */
  syllableOf: (input: { place: NotePlace; verseNumber: number }) => string
  changeSyllable: (input: { place: NotePlace; verseNumber: number; syllable: string }) => void
  /** The marks on a note, saved or not. */
  articulationsOf: (place: NotePlace) => Articulation[]
  toggleArticulation: (input: { place: NotePlace; articulation: Articulation }) => void
  /** The dynamic at a note or rest, saved or not. */
  dynamicOf: (place: NotePlace) => Dynamic | null
  changeDynamic: (input: { place: NotePlace; dynamic: Dynamic | null }) => void
  wordsOf: (place: NotePlace) => string
  repeatSignsOf: (place: NotePlace) => RepeatSigns
  changeRepeatSigns: (input: { place: NotePlace; signs: RepeatSigns }) => void
  timeSignatureOf: (place: NotePlace) => TimeSignature | null
  changeTimeSignature: (input: { place: NotePlace; timeSignature: TimeSignature }) => void
  changeBar: (input: { place: NotePlace; action: BarAction }) => void
  keyFifthsOf: (place: NotePlace) => number | null
  changeKeySignature: (input: { place: NotePlace; fifths: number }) => void
  changeWords: (input: { place: NotePlace; words: string }) => void
  /** Where the slur or hairpin that starts at the note ends, saved or not; null without one. */
  spannerEndOf: (input: { place: NotePlace; kind: SpannerKind }) => string | null
  /** Add, remove, lengthen or shorten a slur or hairpin that starts at the note. */
  changeSpanner: (input: SpannerAction) => void
  /** Take back the last saved change, also one made before a reload. */
  undo: () => void
  redo: () => void
  isSaving: boolean
  /** A change did not reach the server yet. */
  isNotSaved: boolean
  /** An undo, redo, removal or insertion is on its way. */
  isStepRunning: boolean
  errorMessage: string | null
}

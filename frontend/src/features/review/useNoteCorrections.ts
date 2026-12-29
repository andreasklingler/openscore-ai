import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { insertNote, markSheetMistake, removeNote } from '../../api/noteShapes.ts'
import { type NotePlace, type NoteReading, undoNoteCorrection } from '../../api/review.ts'
import type { CurrentNote } from './currentNote.ts'
import { confirmationOf } from './confirmNote.ts'
import { effectOfKey, isNoteKey } from './noteEditing.ts'
import { type LocalReadings, queueEvents, withoutReading } from './noteQueueEvents.ts'
import { NOT_SAVED_NOTICE } from './noteQueueTypes.ts'
import { NoteSaveQueue } from './noteSaveQueue.ts'
import { redoNote } from './redoNote.ts'
import { NoteSteps, type NoteStepEvents } from './noteSteps.ts'
import { useSyllables } from './useSyllables.ts'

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
  /** The first verse's syllable with its hyphens, saved or not. */
  syllableOf: (place: NotePlace) => string
  changeSyllable: (input: { place: NotePlace; syllable: string }) => void
  /** Take back the last saved change, also one made before a reload. */
  undo: () => void
  redo: () => void
  isSaving: boolean
  /** An undo, redo, removal or insertion is on its way. */
  isStepRunning: boolean
  errorMessage: string | null
}

type CorrectionsInput = {
  jobId: string
  scoreVersion: number
  /** The score version the places were loaded for. */
  placesVersion: number
  /** The open note is about to go. */
  onRemoved: () => void
  otherChangeCount: number
}

/** The user's changes of notes are shown at once and saved behind. */
export function useNoteCorrections({
  jobId,
  scoreVersion,
  placesVersion,
  onRemoved,
  otherChangeCount,
}: CorrectionsInput): NoteCorrections {
  const queryClient = useQueryClient()
  const [localReadings, setLocalReadings] = useState<LocalReadings>(new Map())
  const [isSaving, setIsSaving] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isUnreachable, setIsUnreachable] = useState(false)
  const events = queueEvents({
    queryClient,
    jobId,
    scoreVersion,
    setLocalReadings,
    setIsSaving,
    setErrorMessage,
    setIsUnreachable,
  })
  const [queue] = useState(() => new NoteSaveQueue(events))
  useEffect(() => queue.listen(events))
  const [isStepRunning, setIsStepRunning] = useState(false)
  const [markingIds, setMarkingIds] = useState<readonly string[]>([])
  // The issues stay on the screen until the server answers; a second Enter must not send them.
  const [beingConfirmed] = useState(() => new Set<string>())
  const stepEvents: NoteStepEvents = {
    undo: (input) => undoNoteCorrection({ jobId, ...input }),
    redo: (input) => redoNote({ jobId, ...input }),
    reload: events.reload,
    onChanged: (elementId) => {
      setLocalReadings((readings) => withoutReading({ readings, elementId }))
    },
    onFailed: setErrorMessage,
    onSent: () => setErrorMessage(null),
    onBusyChange: setIsStepRunning,
  }
  const [noteSteps] = useState(
    () => new NoteSteps({ events: stepEvents, addStep: (step) => queue.addStep(step) }),
  )
  useEffect(() => noteSteps.listen(stepEvents))
  useEffect(() => noteSteps.recordNewChange(), [noteSteps, otherChangeCount])

  const syllables = useSyllables({ jobId, placesVersion, noteSteps })

  function changeSyllable({ place, syllable }: { place: NotePlace; syllable: string }): void {
    setErrorMessage(null)
    syllables.changeSyllable({ place, expected: readingOf(place), syllable })
  }

  function readingOf(place: NotePlace): NoteReading {
    const local = localReadings.get(place.element_id)
    if (local === undefined) {
      return place.reading
    }
    const placesHoldIt = local.savedAsVersion !== null && placesVersion >= local.savedAsVersion
    return placesHoldIt ? place.reading : local.reading
  }

  function currentNote(place: NotePlace): CurrentNote {
    return { place, reading: readingOf(place) }
  }

  function pressKey({
    place,
    places,
    key,
  }: {
    place: NotePlace
    places: readonly NotePlace[]
    key: string
  }): boolean {
    if (!isNoteKey(key)) {
      return false
    }
    const note = currentNote(place)
    const effect = effectOfKey({ note, allNotes: places.map(currentNote), key })
    setErrorMessage(effect?.kind === 'refused' ? effect.message : null)
    const target = { jobId, elementId: place.element_id, expected: note.reading }
    if (effect?.kind === 'removed') {
      noteSteps.sendInOrder((scoreVersion) => removeNote({ ...target, scoreVersion }))
      onRemoved()
    }
    if (effect?.kind === 'inserted') {
      const { content } = effect
      noteSteps.sendInOrder((scoreVersion) => insertNote({ ...target, scoreVersion, content }))
    }
    if (effect?.kind === 'changed') {
      const local = { reading: effect.reading, savedAsVersion: null }
      setLocalReadings((readings) => new Map(readings).set(place.element_id, local))
      const change = { expected: note.reading, replacement: effect.reading }
      noteSteps.recordNewChange()
      queue.add({ elementId: place.element_id, change })
    }
    return true
  }

  function confirm({ place, issueIds }: { place: NotePlace; issueIds: readonly string[] }): void {
    const elementId = place.element_id
    if (beingConfirmed.has(elementId)) {
      return
    }
    beingConfirmed.add(elementId)
    setErrorMessage(null)
    const send = confirmationOf({ jobId, elementId, reading: readingOf(place), issueIds })
    noteSteps.sendInOrder((scoreVersion) =>
      send(scoreVersion).finally(() => beingConfirmed.delete(elementId)),
    )
  }

  function markAsSheetMistake(place: NotePlace): void {
    const elementId = place.element_id
    setErrorMessage(null)
    setMarkingIds((ids) => [...ids, elementId])
    const target = { jobId, elementId, expected: readingOf(place) }
    const onRefused = () => setMarkingIds((ids) => ids.filter((id) => id !== elementId))
    noteSteps.sendInOrder((scoreVersion) => markSheetMistake({ ...target, scoreVersion }), {
      onRefused,
    })
  }

  function undo(): void {
    setErrorMessage(null)
    // The server's marks say what is left after the undo.
    setMarkingIds([])
    syllables.forgetAll()
    noteSteps.undo()
  }

  function redo(): void {
    setErrorMessage(null)
    syllables.forgetAll()
    noteSteps.redo()
  }

  return {
    readingOf,
    pressKey,
    confirm,
    markAsSheetMistake,
    isBeingMarked: (elementId) => markingIds.includes(elementId),
    syllableOf: syllables.syllableOf,
    changeSyllable,
    undo,
    redo,
    isSaving,
    isStepRunning,
    errorMessage: errorMessage ?? (isUnreachable ? NOT_SAVED_NOTICE : null),
  }
}

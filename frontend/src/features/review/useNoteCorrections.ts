import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { addChordNote, insertNote, removeNote } from '../../api/noteShapes.ts'
import { type NotePlace, type NoteReading, undoNoteCorrection } from '../../api/review.ts'
import type { CurrentNote } from './currentNote.ts'
import { confirmationOf } from './confirmNote.ts'
import { effectOfKey, isNoteKey } from './noteEditing.ts'
import { type LocalReadings, queueEvents, withoutReading } from './noteQueueEvents.ts'
import { NOT_SAVED_NOTICE, type NoteCorrections } from './noteQueueTypes.ts'
import { NoteSaveQueue } from './noteSaveQueue.ts'
import { redoNote } from './redoNote.ts'
import { NoteSteps, type NoteStepEvents } from './noteSteps.ts'
import { useAnnotations } from './useAnnotations.ts'
import { spannerActionOfKey } from './useSpanners.ts'
import { articulationOfKey } from './useArticulations.ts'
import { useSheetMistakeMarks } from './useSheetMistakeMarks.ts'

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
  // A change made elsewhere, such as a put back, is new: nothing is left to redo.
  useEffect(() => noteSteps.recordNewChange(), [noteSteps, otherChangeCount])

  const annotations = useAnnotations({
    jobId,
    placesVersion,
    noteSteps,
    readingOf,
    onChange: () => setErrorMessage(null),
  })
  const sheetMistakes = useSheetMistakeMarks({ jobId, noteSteps })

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
    const articulation = articulationOfKey(key)
    if (articulation !== undefined) {
      annotations.toggleArticulation({ place, articulation })
      return true
    }
    const action = spannerActionOfKey(key)
    if (action !== undefined) {
      annotations.changeSpanner({ place, places, action })
      return true
    }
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
    if (effect?.kind === 'chord_note') {
      const { pitch } = effect
      noteSteps.sendInOrder((scoreVersion) => addChordNote({ ...target, scoreVersion, pitch }))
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
    setErrorMessage(null)
    sheetMistakes.mark({ place, expected: readingOf(place) })
  }

  function undo(): void {
    setErrorMessage(null)
    // The server's marks say what is left after the undo.
    sheetMistakes.forgetAll()
    annotations.forgetAll()
    noteSteps.undo()
  }

  function redo(): void {
    setErrorMessage(null)
    annotations.forgetAll()
    noteSteps.redo()
  }

  const unreachableNotice = isUnreachable ? NOT_SAVED_NOTICE : null
  return {
    readingOf,
    pressKey,
    confirm,
    markAsSheetMistake,
    isBeingMarked: sheetMistakes.isBeingMarked,
    syllableOf: annotations.syllableOf,
    changeSyllable: annotations.changeSyllable,
    articulationsOf: annotations.articulationsOf,
    toggleArticulation: annotations.toggleArticulation,
    dynamicOf: annotations.dynamicOf,
    changeDynamic: annotations.changeDynamic,
    spannerEndOf: annotations.spannerEndOf,
    changeSpanner: annotations.changeSpanner,
    undo,
    redo,
    isSaving,
    // The queue keeps its own flag; other steps only say so in their message.
    isNotSaved: isUnreachable || errorMessage === NOT_SAVED_NOTICE,
    isStepRunning,
    errorMessage: errorMessage ?? unreachableNotice,
  }
}

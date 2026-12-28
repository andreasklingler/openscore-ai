import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { insertNote, removeNote } from '../../api/noteShapes.ts'
import { type NotePlace, type NoteReading, undoNoteCorrection } from '../../api/review.ts'
import type { CurrentNote } from './currentNote.ts'
import { effectOfKey, isNoteKey } from './noteEditing.ts'
import { type LocalReadings, queueEvents, withoutReading } from './noteQueueEvents.ts'
import { NoteSaveQueue, NOT_SAVED_NOTICE } from './noteSaveQueue.ts'
import { redoNote } from './redoNote.ts'
import { NoteUndo, type NoteUndoEvents } from './noteUndo.ts'

export type NoteCorrections = {
  /** What a note says after the user's changes, saved or not. */
  readingOf: (place: NotePlace) => NoteReading
  /** Whether the open note took the key. */
  pressKey: (input: { place: NotePlace; places: readonly NotePlace[]; key: string }) => boolean
  /** Take back the last saved change, also one made before a reload. */
  undo: () => void
  redo: () => void
  isSaving: boolean
  /** An undo, redo, removal or insertion is on its way. */
  isUndoing: boolean
  errorMessage: string | null
}

type CorrectionsInput = {
  jobId: string
  scoreVersion: number
  /** The score version the places were loaded for. */
  placesVersion: number
  /** The open note is about to go. */
  onRemoved: () => void
}

/** The user's changes of notes are shown at once and saved behind. */
export function useNoteCorrections({
  jobId,
  scoreVersion,
  placesVersion,
  onRemoved,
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
  const [isUndoing, setIsUndoing] = useState(false)
  const undoEvents: NoteUndoEvents = {
    undo: (input) => undoNoteCorrection({ jobId, ...input }),
    redo: (input) => redoNote({ jobId, ...input }),
    reload: events.reload,
    onChanged: (elementId) => {
      setLocalReadings((readings) => withoutReading({ readings, elementId }))
    },
    onFailed: setErrorMessage,
    onSent: () => setErrorMessage(null),
    onBusyChange: setIsUndoing,
  }
  const [noteUndo] = useState(
    () => new NoteUndo({ events: undoEvents, addStep: (run) => queue.addStep(run) }),
  )
  useEffect(() => noteUndo.listen(undoEvents))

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
      noteUndo.change((version) => removeNote({ ...target, scoreVersion: version }))
      onRemoved()
    }
    if (effect?.kind === 'inserted') {
      const { content } = effect
      noteUndo.change((version) => insertNote({ ...target, scoreVersion: version, content }))
    }
    if (effect?.kind === 'changed') {
      const local = { reading: effect.reading, savedAsVersion: null }
      setLocalReadings((readings) => new Map(readings).set(place.element_id, local))
      const change = { expected: note.reading, replacement: effect.reading }
      noteUndo.recordNewChange()
      queue.add({ elementId: place.element_id, change })
    }
    return true
  }

  function undo(): void {
    setErrorMessage(null)
    noteUndo.undo()
  }

  function redo(): void {
    setErrorMessage(null)
    noteUndo.redo()
  }

  const unreachableNotice = isUnreachable ? NOT_SAVED_NOTICE : null
  return {
    readingOf,
    pressKey,
    undo,
    redo,
    isSaving,
    isUndoing,
    errorMessage: errorMessage ?? unreachableNotice,
  }
}

import { type QueryClient, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import type { ReviewStateResponse as ReviewState } from '../../api/apiClient.ts'
import {
  correctNote,
  fetchNotePlaces,
  type NotePlace,
  type NoteReading,
  undoNoteCorrection,
} from '../../api/review.ts'
import { reviewStateQueryKey } from '../../lib/queryKeys.ts'
import { type CurrentNote, effectOfKey, isNoteKey } from './noteEditing.ts'
import { NoteSaveQueue, type NoteSaveQueueEvents } from './noteSaveQueue.ts'
import { NoteUndo, type NoteUndoEvents } from './noteUndo.ts'

type LocalReading = {
  reading: NoteReading
  /** The score version that holds it; null while it is not saved. */
  savedAsVersion: number | null
}

type LocalReadings = ReadonlyMap<string, LocalReading>

export type NoteCorrections = {
  /** What a note says after the user's changes, saved or not. */
  readingOf: (place: NotePlace) => NoteReading
  /** Whether the open note took the key. */
  pressKey: (input: { place: NotePlace; places: readonly NotePlace[]; key: string }) => boolean
  /** Take back the last saved change, also one made before a reload. */
  undo: () => void
  redo: () => void
  isSaving: boolean
  isUndoing: boolean
  errorMessage: string | null
}

type CorrectionsInput = {
  jobId: string
  scoreVersion: number
  /** The score version the places were loaded for. */
  placesVersion: number
}

function withoutReading({
  readings,
  elementId,
}: {
  readings: LocalReadings
  elementId: string
}): LocalReadings {
  const remaining = new Map(readings)
  remaining.delete(elementId)
  return remaining
}

function queueEvents({
  queryClient,
  jobId,
  scoreVersion,
  setLocalReadings,
  setIsSaving,
  setErrorMessage,
  setIsUnreachable,
}: {
  queryClient: QueryClient
  jobId: string
  scoreVersion: number
  setLocalReadings: (update: (readings: LocalReadings) => LocalReadings) => void
  setIsSaving: (isSaving: boolean) => void
  setErrorMessage: (message: string | null) => void
  setIsUnreachable: (isUnreachable: boolean) => void
}): NoteSaveQueueEvents {
  return {
    send: (correction) => correctNote({ jobId, ...correction }),
    loadedVersion: () => scoreVersion,
    currentReading: async ({ elementId, version }) => {
      const places = await fetchNotePlaces({ jobId, scoreVersion: version })
      return places.find((place) => place.element_id === elementId)?.reading
    },
    reload: async () => {
      const queryKey = reviewStateQueryKey(jobId)
      await queryClient.invalidateQueries({ queryKey })
      return queryClient.getQueryData<ReviewState>(queryKey)?.score_version ?? scoreVersion
    },
    onUnreachable: () => setIsUnreachable(true),
    onSaved: ({ elementId, replacement, version }) => {
      setIsUnreachable(false)
      setLocalReadings((readings) => {
        const isLatest = readings.get(elementId)?.reading === replacement
        const saved = { reading: replacement, savedAsVersion: version }
        return isLatest ? new Map(readings).set(elementId, saved) : readings
      })
    },
    onRefused: ({ elementId, message }) => {
      setIsUnreachable(false)
      setLocalReadings((readings) => withoutReading({ readings, elementId }))
      setErrorMessage(message)
    },
    onBusyChange: setIsSaving,
  }
}

/** The user's changes of notes are shown at once and saved behind. */
export function useNoteCorrections({
  jobId,
  scoreVersion,
  placesVersion,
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
    redo: events.send,
    reload: events.reload,
    onChanged: (elementId) => {
      setLocalReadings((readings) => withoutReading({ readings, elementId }))
    },
    onFailed: setErrorMessage,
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
    const effect = effectOfKey({ note, barNotes: places.map(currentNote), key })
    setErrorMessage(effect?.kind === 'refused' ? effect.message : null)
    if (effect?.kind === 'changed') {
      const local = { reading: effect.reading, savedAsVersion: null }
      setLocalReadings((readings) => new Map(readings).set(place.element_id, local))
      const change = { expected: note.reading, replacement: effect.reading }
      noteUndo.noteNewChange()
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

  const unreachableNotice = isUnreachable ? 'Not saved yet. It is sent again.' : null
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

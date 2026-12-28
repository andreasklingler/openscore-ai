import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'

import { correctNote, type NotePlace, type NoteReading } from '../../api/review.ts'
import { reviewStateQueryKey } from '../../lib/queryKeys.ts'
import { editedReading } from './noteEditing.ts'

type UnsavedChange = {
  expected: NoteReading
  replacement: NoteReading
}

export type NoteCorrections = {
  /** What a note says after the user's changes, saved or not. */
  readingOf: (place: NotePlace) => NoteReading
  pressKey: (input: { place: NotePlace; key: string }) => boolean
  isSaving: boolean
  errorMessage: string | null
}

/**
 * The user's changes of notes are shown at once and saved one after another behind, each on
 * the score version the one before produced.
 */
export function useNoteCorrections({
  jobId,
  scoreVersion,
}: {
  jobId: string
  scoreVersion: number
}): NoteCorrections {
  const queryClient = useQueryClient()
  const unsavedChanges = useRef(new Map<string, UnsavedChange>())
  const savedVersion = useRef(scoreVersion)
  const isSendingRef = useRef(false)
  const [changedReadings, setChangedReadings] = useState<ReadonlyMap<string, NoteReading>>(
    new Map(),
  )
  const [isSaving, setIsSaving] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  async function saveNext(): Promise<void> {
    const [next] = unsavedChanges.current
    if (next === undefined) {
      return
    }
    const [elementId, change] = next
    unsavedChanges.current.delete(elementId)
    const version = Math.max(savedVersion.current, scoreVersion)
    await correctNote({ jobId, elementId, scoreVersion: version, ...change })
    savedVersion.current = version + 1
    await saveNext()
  }

  async function saveAll(): Promise<void> {
    isSendingRef.current = true
    setIsSaving(true)
    try {
      await saveNext()
    } catch (error) {
      // What was not saved is dropped, so the screen shows what the score really says.
      unsavedChanges.current.clear()
      setChangedReadings(new Map())
      setErrorMessage(error instanceof Error ? error.message : 'The change was not saved.')
    }
    isSendingRef.current = false
    setIsSaving(false)
    await queryClient.invalidateQueries({ queryKey: reviewStateQueryKey(jobId) })
  }

  function readingOf(place: NotePlace): NoteReading {
    return changedReadings.get(place.element_id) ?? place.reading
  }

  function pressKey({ place, key }: { place: NotePlace; key: string }): boolean {
    const before = readingOf(place)
    const after = editedReading({ place, reading: before, key })
    if (after === null) {
      return false
    }
    const waiting = unsavedChanges.current.get(place.element_id)
    const expected = waiting?.expected ?? before
    unsavedChanges.current.set(place.element_id, { expected, replacement: after })
    setChangedReadings((readings) => new Map(readings).set(place.element_id, after))
    setErrorMessage(null)
    if (!isSendingRef.current) {
      void saveAll()
    }
    return true
  }

  return { readingOf, pressKey, isSaving, errorMessage }
}

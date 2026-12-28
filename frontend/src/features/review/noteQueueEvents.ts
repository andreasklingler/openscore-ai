import type { QueryClient } from '@tanstack/react-query'

import type { ReviewStateResponse as ReviewState } from '../../api/apiClient.ts'
import { correctNote, fetchNotePlaces, type NoteReading } from '../../api/review.ts'
import { reviewStateQueryKey } from '../../lib/queryKeys.ts'
import type { NoteSaveQueueEvents } from './noteQueueTypes.ts'

type LocalReading = {
  reading: NoteReading
  /** The score version that holds it; null while it is not saved. */
  savedAsVersion: number | null
}

export type LocalReadings = ReadonlyMap<string, LocalReading>

export function withoutReading({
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

/** What happens to the shown readings as the queue saves the changes. */
export function queueEvents({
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

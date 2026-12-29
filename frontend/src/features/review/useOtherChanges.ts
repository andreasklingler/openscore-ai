import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import type { ReviewStateResponse as ReviewState } from '../../api/apiClient.ts'
import { reviewStateQueryKey } from '../../lib/queryKeys.ts'
import { whenNotesAreSaved } from './noteSaveQueue.ts'

/** Changes of the score made outside the drawn score, such as putting a bar back. */
export function useOtherChanges({ jobId, scoreVersion }: { jobId: string; scoreVersion: number }) {
  const queryClient = useQueryClient()
  const [changeCount, setChangeCount] = useState(0)

  /** Clears the redo list, waits for unsaved notes and returns the score version to change. */
  async function prepareChange(): Promise<number> {
    setChangeCount((count) => count + 1)
    await whenNotesAreSaved()
    const queryKey = reviewStateQueryKey(jobId)
    await queryClient.invalidateQueries({ queryKey })
    return queryClient.getQueryData<ReviewState>(queryKey)?.score_version ?? scoreVersion
  }

  return { changeCount, prepareChange }
}

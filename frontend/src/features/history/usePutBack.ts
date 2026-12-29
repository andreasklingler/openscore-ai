import { useMutation, useQueryClient } from '@tanstack/react-query'

import { type BarPutBack, putBarBack } from '../../api/noteShapes.ts'
import { reviewStateQueryKey } from '../../lib/queryKeys.ts'

type PutBackInput = Pick<BarPutBack, 'voiceId' | 'changedInVersion'> & {
  /** A newer version than this one is refused; null to change the latest. */
  listedOnVersion: number | null
}

type PutBackSetup = Pick<BarPutBack, 'jobId'> & {
  /** Returns the score version to change, once nothing else is being saved. */
  prepareChange: () => Promise<number>
}

/** Put a bar back, then load the score again, also after a refusal: it may have changed. */
export function usePutBack({ jobId, prepareChange }: PutBackSetup) {
  const queryClient = useQueryClient()
  const mutation = useMutation({
    mutationFn: async ({ listedOnVersion, ...bar }: PutBackInput) => {
      // Waited for in both cases, so that unsaved notes are not lost.
      const latestVersion = await prepareChange()
      const scoreVersion = listedOnVersion ?? latestVersion
      await putBarBack({ jobId, scoreVersion, ...bar })
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: reviewStateQueryKey(jobId) }),
  })
  return {
    putBack: mutation.mutate,
    isPending: mutation.isPending,
    errorMessage: mutation.error?.message ?? null,
  }
}

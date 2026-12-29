import { useMutation, useQueryClient } from '@tanstack/react-query'

import { type BarPutBack, putBarBack } from '../../api/noteShapes.ts'
import { reviewStateQueryKey } from '../../lib/queryKeys.ts'

type PutBackInput = Pick<BarPutBack, 'voiceId' | 'changedInVersion'>

type PutBackSetup = Pick<BarPutBack, 'jobId'> & {
  /** Returns the score version to change, once nothing else is being saved. */
  prepareChange: () => Promise<number>
}

/** Put a bar back, then load the score again, also after a refusal: it may have changed. */
export function usePutBack({ jobId, prepareChange }: PutBackSetup) {
  const queryClient = useQueryClient()
  const mutation = useMutation({
    mutationFn: async (input: PutBackInput) => {
      const scoreVersion = await prepareChange()
      await putBarBack({ jobId, scoreVersion, ...input })
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: reviewStateQueryKey(jobId) }),
  })
  return {
    putBack: mutation.mutate,
    isPending: mutation.isPending,
    errorMessage: mutation.error?.message ?? null,
  }
}

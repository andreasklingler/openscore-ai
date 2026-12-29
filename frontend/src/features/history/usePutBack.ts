import { useMutation, useQueryClient } from '@tanstack/react-query'

import { type BarPutBack, putBarBack } from '../../api/noteShapes.ts'
import { reviewStateQueryKey } from '../../lib/queryKeys.ts'

type PutBackInput = Pick<BarPutBack, 'voiceId' | 'changedInVersion'>

/** Put a bar back, then load the score again, also after a refusal: it may have changed. */
export function usePutBack({ jobId, scoreVersion }: Pick<BarPutBack, 'jobId' | 'scoreVersion'>) {
  const queryClient = useQueryClient()
  const mutation = useMutation({
    mutationFn: (input: PutBackInput) => putBarBack({ jobId, scoreVersion, ...input }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: reviewStateQueryKey(jobId) }),
  })
  return {
    putBack: mutation.mutate,
    isPending: mutation.isPending,
    errorMessage: mutation.error?.message ?? null,
  }
}

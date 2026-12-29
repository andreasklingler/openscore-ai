import { useMutation, useQueryClient } from '@tanstack/react-query'

import { cancelCheck } from '../../api/checks.ts'
import type { ScoreVersionOfJob } from '../../api/review.ts'
import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { checksQueryKey } from '../../lib/queryKeys.ts'
import { describeProgress } from './checkText.ts'
import { useChecks } from './useChecks.ts'

/** How far the check is, with Cancel; afterwards how it ended. */
export function CheckProgressLine({ jobId, scoreVersion }: ScoreVersionOfJob) {
  const queryClient = useQueryClient()
  const progress = useChecks({ jobId, scoreVersion }).data?.progress ?? null
  const cancel = useMutation({
    mutationFn: () => cancelCheck(jobId),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: checksQueryKey({ jobId, scoreVersion }) }),
  })
  if (progress === null) {
    return null
  }
  return (
    <Notice tone="info" role="status">
      {describeProgress(progress)}{' '}
      {progress.state === 'running' && (
        <Button variant="secondary" disabled={cancel.isPending} onClick={() => cancel.mutate()}>
          Cancel
        </Button>
      )}
    </Notice>
  )
}

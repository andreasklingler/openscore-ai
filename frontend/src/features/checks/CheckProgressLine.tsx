import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'

import { cancelCheck } from './checksApi.ts'
import type { ScoreVersionOfJob } from '../../api/review.ts'
import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { checksQueryKey, jobQueryKey } from '../../lib/queryKeys.ts'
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
  const hasEnded = progress !== null && progress.state !== 'running'
  useEffect(() => {
    // The job says what the AI calls cost, which a check adds to.
    if (hasEnded) {
      void queryClient.invalidateQueries({ queryKey: jobQueryKey(jobId), exact: true })
    }
  }, [hasEnded, jobId, queryClient])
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
      {cancel.error !== null && <span role="alert">{cancel.error.message}</span>}
    </Notice>
  )
}

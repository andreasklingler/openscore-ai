import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { fetchChecks } from '../../api/checks.ts'
import type { ScoreVersionOfJob } from '../../api/review.ts'
import { checksQueryKey } from '../../lib/queryKeys.ts'

const POLL_INTERVAL_MS = 1000

/** The running or last check and the open proposals, asked again while a check runs. */
export function useChecks({ jobId, scoreVersion }: ScoreVersionOfJob) {
  return useQuery({
    queryKey: checksQueryKey({ jobId, scoreVersion }),
    queryFn: () => fetchChecks(jobId),
    placeholderData: keepPreviousData,
    refetchInterval: (query) => {
      const isRunning = query.state.data?.progress?.state === 'running'
      return isRunning ? POLL_INTERVAL_MS : false
    },
  })
}

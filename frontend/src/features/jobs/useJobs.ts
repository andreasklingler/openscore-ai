import { useQuery } from '@tanstack/react-query'

import { fetchJobs } from '../../api/jobs.ts'
import { JOBS_QUERY_KEY } from '../../lib/queryKeys.ts'
import { isAnyJobInProgress } from './jobProgress.ts'

/** How often the job list is fetched again while a job is in progress. */
export const JOB_POLL_INTERVAL_MILLISECONDS = 2000

/** All jobs, fetched again every `JOB_POLL_INTERVAL_MILLISECONDS` while any of them is in progress. */
export function useJobs() {
  return useQuery({
    queryKey: JOBS_QUERY_KEY,
    queryFn: fetchJobs,
    refetchInterval: (query) => {
      const jobs = query.state.data ?? []
      return isAnyJobInProgress(jobs) ? JOB_POLL_INTERVAL_MILLISECONDS : false
    },
  })
}

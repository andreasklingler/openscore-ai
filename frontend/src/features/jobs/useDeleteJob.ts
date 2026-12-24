import { useMutation, useQueryClient } from '@tanstack/react-query'

import { deleteJob } from '../../api/jobs.ts'
import { JOBS_QUERY_KEY } from '../../lib/queryKeys.ts'

/** Delete a job. The job list is fetched again afterwards, also when the backend refused. */
export function useDeleteJob() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: deleteJob,
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: JOBS_QUERY_KEY })
    },
  })
}

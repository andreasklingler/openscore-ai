import { useQuery } from '@tanstack/react-query'

import { fetchReviewState } from '../../api/review.ts'
import { fetchVoices } from '../../api/voiceSheets.ts'
import { reviewStateQueryKey, voicesQueryKey } from '../../lib/queryKeys.ts'

/** The voices that can get a sheet of their own. */
export function useVoices(jobId: string) {
  return useQuery({ queryKey: voicesQueryKey(jobId), queryFn: () => fetchVoices(jobId) })
}

/** The open places of the review, to warn about doubtful voices. */
export function useOpenIssues(jobId: string) {
  return useQuery({
    queryKey: reviewStateQueryKey(jobId),
    queryFn: () => fetchReviewState(jobId),
    select: (reviewState) => reviewState.open_issues,
  })
}

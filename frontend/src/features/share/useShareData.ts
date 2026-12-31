import { useQuery } from '@tanstack/react-query'

import { fetchTransposition, type TranspositionRequest } from '../../api/jobs.ts'
import { fetchReviewState } from '../../api/review.ts'
import { fetchVoices } from '../../api/voiceSheets.ts'
import { reviewStateQueryKey, transpositionQueryKey, voicesQueryKey } from '../../lib/queryKeys.ts'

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

/** The keys and range warnings of the chosen move; nothing to ask while the piece is not moved. */
export function useTransposition({ jobId, semitones }: TranspositionRequest) {
  return useQuery({
    queryKey: transpositionQueryKey({ jobId, semitones }),
    queryFn: () => fetchTransposition({ jobId, semitones }),
    enabled: semitones !== 0,
  })
}

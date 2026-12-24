import { type QueryClient, useQuery, useQueryClient } from '@tanstack/react-query'

import { fetchJob } from '../../api/jobs.ts'
import { fetchReviewState, fetchScoreMusicXml, type ScoreVersionOfJob } from '../../api/review.ts'
import { jobQueryKey, renderedScoreQueryKey, reviewStateQueryKey } from './reviewQueryKeys.ts'
import { renderMusicXmlAsSvgPages } from './verovioScoreRenderer.ts'

/** How often the job and its review are fetched again while the worker still changes them. */
export const REVIEW_POLL_INTERVAL_MILLISECONDS = 2000

/** The reviewed job, for its file name, page count and pages; fetched again while a page is retried. */
export function useReviewedJob(jobId: string) {
  return useQuery({
    queryKey: jobQueryKey(jobId),
    queryFn: () => fetchJob(jobId),
    refetchInterval: (query) =>
      query.state.data?.state === 'retrying_page' ? REVIEW_POLL_INTERVAL_MILLISECONDS : false,
  })
}

export type ReviewStateQueryInput = {
  jobId: string
  /** False once the review is finished: the backend then answers the review with 409. */
  isEnabled: boolean
}

/**
 * Fetch the review, and draw the score again once a part sheet check has ended: the check can
 * change notes without a new score version.
 */
async function fetchReviewStateAndDropOldDrawings({
  jobId,
  queryClient,
}: {
  jobId: string
  queryClient: QueryClient
}) {
  const queryKey = reviewStateQueryKey(jobId)
  const previous = queryClient.getQueryData<Awaited<ReturnType<typeof fetchReviewState>>>(queryKey)
  const reviewState = await fetchReviewState(jobId)
  const hasCheckEnded =
    previous?.is_checking_part_sheets === true && reviewState.is_checking_part_sheets !== true
  if (hasCheckEnded) {
    await queryClient.invalidateQueries({ queryKey: [...jobQueryKey(jobId), 'score'] })
  }
  return reviewState
}

/** The open issues and current score version, fetched again while the worker changes them. */
export function useReviewState({ jobId, isEnabled }: ReviewStateQueryInput) {
  const queryClient = useQueryClient()
  return useQuery({
    queryKey: reviewStateQueryKey(jobId),
    queryFn: () => fetchReviewStateAndDropOldDrawings({ jobId, queryClient }),
    enabled: isEnabled,
    refetchInterval: (query) => {
      const reviewState = query.state.data
      const isChanging =
        reviewState?.job_state === 'retrying_page' || reviewState?.is_checking_part_sheets === true
      return isChanging ? REVIEW_POLL_INTERVAL_MILLISECONDS : false
    },
  })
}

async function fetchAndRenderScore({ jobId, scoreVersion }: ScoreVersionOfJob): Promise<string[]> {
  const musicXml = await fetchScoreMusicXml({ jobId, scoreVersion })
  return renderMusicXmlAsSvgPages(musicXml)
}

/** One score version drawn as SVG pages. A score version never changes, so it is drawn once. */
export function useRenderedScore(scoreVersionOfJob: ScoreVersionOfJob) {
  return useQuery({
    queryKey: renderedScoreQueryKey(scoreVersionOfJob),
    queryFn: () => fetchAndRenderScore(scoreVersionOfJob),
    staleTime: Infinity,
  })
}

import { useQuery } from '@tanstack/react-query'

import { fetchJob } from '../../api/jobs.ts'
import { fetchReviewState, fetchScoreMusicXml, type ScoreVersionOfJob } from '../../api/review.ts'
import { jobQueryKey, renderedScoreQueryKey, reviewStateQueryKey } from './reviewQueryKeys.ts'
import { renderMusicXmlAsSvgPages } from './verovioScoreRenderer.ts'

/** How often the job and its review are fetched again while a page is being read again. */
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

/** The open issues and current score version, fetched again while a page is retried. */
export function useReviewState({ jobId, isEnabled }: ReviewStateQueryInput) {
  return useQuery({
    queryKey: reviewStateQueryKey(jobId),
    queryFn: () => fetchReviewState(jobId),
    enabled: isEnabled,
    refetchInterval: (query) =>
      query.state.data?.job_state === 'retrying_page' ? REVIEW_POLL_INTERVAL_MILLISECONDS : false,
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

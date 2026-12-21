import { skipToken, useQuery } from '@tanstack/react-query'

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

/** The open issues and current score version, fetched again while a page is retried. */
export function useReviewState(jobId: string) {
  return useQuery({
    queryKey: reviewStateQueryKey(jobId),
    queryFn: () => fetchReviewState(jobId),
    refetchInterval: (query) =>
      query.state.data?.job_state === 'retrying_page' ? REVIEW_POLL_INTERVAL_MILLISECONDS : false,
  })
}

async function fetchAndRenderScore({ jobId, scoreVersion }: ScoreVersionOfJob): Promise<string[]> {
  const musicXml = await fetchScoreMusicXml({ jobId, scoreVersion })
  return renderMusicXmlAsSvgPages(musicXml)
}

/**
 * One score version drawn as SVG pages; waits until the version is known. A score version never
 * changes, so its drawing is never fetched again.
 */
export function useRenderedScore({
  jobId,
  scoreVersion,
}: {
  jobId: string
  scoreVersion: number | undefined
}) {
  return useQuery({
    queryKey: renderedScoreQueryKey({ jobId, scoreVersion }),
    queryFn:
      scoreVersion === undefined ? skipToken : () => fetchAndRenderScore({ jobId, scoreVersion }),
    staleTime: Infinity,
  })
}

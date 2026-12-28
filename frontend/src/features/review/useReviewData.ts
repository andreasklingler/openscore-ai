import { fetchSheetMistakes } from '../../api/noteShapes.ts'
import { sheetMistakesQueryKey } from '../../lib/queryKeys.ts'
import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { fetchJob } from '../../api/jobs.ts'
import {
  fetchNotePlaces,
  fetchReviewState,
  fetchScoreMusicXml,
  type ScoreVersionOfJob,
} from '../../api/review.ts'
import {
  jobQueryKey,
  notePlacesQueryKey,
  renderedScoreQueryKey,
  reviewStateQueryKey,
} from '../../lib/queryKeys.ts'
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

/** The open issues and current score version, fetched again while the backend changes them. */
export function useReviewState({ jobId, isEnabled }: ReviewStateQueryInput) {
  return useQuery({
    queryKey: reviewStateQueryKey(jobId),
    queryFn: () => fetchReviewState(jobId),
    enabled: isEnabled,
    refetchInterval: (query) => {
      const reviewState = query.state.data
      const isChanging =
        reviewState?.job_state === 'retrying_page' ||
        reviewState?.is_checking_part_sheets ||
        reviewState?.is_rechecking
      return isChanging ? REVIEW_POLL_INTERVAL_MILLISECONDS : false
    },
  })
}

async function fetchAndRenderScore({ jobId, scoreVersion }: ScoreVersionOfJob): Promise<string[]> {
  const musicXml = await fetchScoreMusicXml({ jobId, scoreVersion })
  return renderMusicXmlAsSvgPages(musicXml)
}

export type RenderedScoreInput = ScoreVersionOfJob & {
  /** The AI's answers change what one score version looks like. */
  aiRevision: string
}

/** One score version drawn as SVG pages, drawn again only when the AI's answers change. */
export function useRenderedScore(scoreVersionOfJob: RenderedScoreInput) {
  return useQuery({
    queryKey: renderedScoreQueryKey(scoreVersionOfJob),
    queryFn: () => fetchAndRenderScore(scoreVersionOfJob),
    staleTime: Infinity,
    // The old drawing stays until the new one is ready, so the page does not jump.
    placeholderData: keepPreviousData,
  })
}

/** Where the notes are on the pages; the AI's answers change them within one score version. */
export function useNotePlaces(scoreVersionOfJob: RenderedScoreInput) {
  return useQuery({
    queryKey: notePlacesQueryKey(scoreVersionOfJob),
    queryFn: () => fetchNotePlaces(scoreVersionOfJob),
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  })
}

export function useSheetMistakes({ jobId, scoreVersion }: ScoreVersionOfJob) {
  return useQuery({
    queryKey: sheetMistakesQueryKey({ jobId, scoreVersion }),
    queryFn: () => fetchSheetMistakes(jobId),
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  })
}

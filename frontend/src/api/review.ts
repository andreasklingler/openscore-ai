import { apiClient, type ReviewStateResponse } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'

/** The review of a job: its current score version and its open issues in review order. */
export async function fetchReviewState(jobId: string): Promise<ReviewStateResponse> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/review', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

export type ScoreVersionOfJob = {
  jobId: string
  scoreVersion: number
}

/** One score version of a job as MusicXML text, for rendering. */
export async function fetchScoreMusicXml({
  jobId,
  scoreVersion,
}: ScoreVersionOfJob): Promise<string> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/score.musicxml', {
    params: { path: { job_id: jobId }, query: { version: scoreVersion } },
    parseAs: 'text',
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

export type PageOfJob = {
  jobId: string
  pageNumber: number
}

/** Where the browser loads the PNG image of one page, for an `<img>` element. */
export function pageImageUrl({ jobId, pageNumber }: PageOfJob): string {
  const encodedJobId = encodeURIComponent(jobId)
  return `/api/v1/jobs/${encodedJobId}/pages/${pageNumber}/image`
}

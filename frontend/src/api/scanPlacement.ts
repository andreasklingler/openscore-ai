import {
  apiClient,
  type PagePlacementRequest,
  type PlacementSuggestionResponse,
} from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'

const PLACEMENT_PATH = '/api/v1/jobs/{job_id}/part-sheets/{source_number}/placement'

export type ScanOfJob = {
  jobId: string
  sourceNumber: number
}

/** What each page of a read scan probably is. */
export async function fetchPlacementSuggestion({
  jobId,
  sourceNumber,
}: ScanOfJob): Promise<PlacementSuggestionResponse> {
  const { data, error } = await apiClient.GET(PLACEMENT_PATH, {
    params: { path: { job_id: jobId, source_number: sourceNumber } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

/** Add pages of a scan to the score, seen on a score version. */
export async function addScanToScore({
  scan,
  scoreVersion,
  pages,
}: {
  scan: ScanOfJob
  scoreVersion: number
  pages: PagePlacementRequest[]
}): Promise<void> {
  const { error } = await apiClient.POST(PLACEMENT_PATH, {
    params: { path: { job_id: scan.jobId, source_number: scan.sourceNumber } },
    body: { score_version: scoreVersion, pages },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

/** Take a scan out of the score again, seen on a score version. */
export async function takeScanOutOfScore({
  scan,
  scoreVersion,
}: {
  scan: ScanOfJob
  scoreVersion: number
}): Promise<void> {
  const { error } = await apiClient.DELETE(PLACEMENT_PATH, {
    params: {
      path: { job_id: scan.jobId, source_number: scan.sourceNumber },
      query: { score_version: scoreVersion },
    },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

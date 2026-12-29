import {
  apiClient,
  type PagePlacementRequest,
  type PartSheetListResponse,
  type PartSheetResponse,
  type PlacementSuggestionResponse,
} from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'

/** The part sheets of a job, in upload order, and the parts they can be matched to. */
export async function fetchPartSheets(jobId: string): Promise<PartSheetListResponse> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/part-sheets', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

function formDataWithFile({ file }: { file: Blob }): FormData {
  const formData = new FormData()
  formData.append('file', file)
  return formData
}

/** Upload one singer's or instrument's music for a job. */
export async function uploadPartSheet({
  jobId,
  pdfFile,
}: {
  jobId: string
  pdfFile: File
}): Promise<PartSheetResponse> {
  const { data, error } = await apiClient.POST('/api/v1/jobs/{job_id}/part-sheets', {
    params: { path: { job_id: jobId } },
    body: { file: pdfFile },
    bodySerializer: formDataWithFile,
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

/** Remove a part sheet with its file. */
export async function deletePartSheet({
  jobId,
  sourceNumber,
}: {
  jobId: string
  sourceNumber: number
}): Promise<void> {
  const { error } = await apiClient.DELETE('/api/v1/jobs/{job_id}/part-sheets/{source_number}', {
    params: { path: { job_id: jobId, source_number: sourceNumber } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

/** Say which part of the score a sheet is, or with null that it is not chosen. */
export async function choosePartOfSheet({
  jobId,
  sourceNumber,
  partId,
}: {
  jobId: string
  sourceNumber: number
  partId: string | null
}): Promise<PartSheetResponse> {
  const { data, error } = await apiClient.PUT(
    '/api/v1/jobs/{job_id}/part-sheets/{source_number}/part',
    {
      params: { path: { job_id: jobId, source_number: sourceNumber } },
      body: { part_id: partId },
    },
  )
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

/** The image of one page of a part sheet. */
export function partSheetPageImageUrl({
  jobId,
  sourceNumber,
  pageNumber,
}: {
  jobId: string
  sourceNumber: number
  pageNumber: number
}): string {
  const encodedJobId = encodeURIComponent(jobId)
  return `/api/v1/jobs/${encodedJobId}/part-sheets/${sourceNumber}/pages/${pageNumber}/image`
}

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

export type ScanAddition = {
  scoreVersion: number
  pages: PagePlacementRequest[]
}

/** Add pages of a scan to the score, seen on a score version. */
export async function addScanToScore({
  scan,
  addition: { scoreVersion, pages },
}: {
  scan: ScanOfJob
  addition: ScanAddition
}): Promise<void> {
  const { error } = await apiClient.POST(PLACEMENT_PATH, {
    params: { path: { job_id: scan.jobId, source_number: scan.sourceNumber } },
    body: { score_version: scoreVersion, pages },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

/** Take a scan out of the score again. */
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

import { apiClient, type ExportFormat, type JobResponse } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'

/** List every job with the status of its pages, newest first. */
export async function fetchJobs(): Promise<JobResponse[]> {
  const { data, error } = await apiClient.GET('/api/v1/jobs')
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data.jobs
}

type UploadForm = { file: Blob; check_parts_first: boolean; read_overnight?: boolean }

function formDataWithUpload({ file, check_parts_first, read_overnight }: UploadForm): FormData {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('check_parts_first', String(check_parts_first))
  formData.append('read_overnight', String(read_overnight ?? false))
  return formData
}

/** Upload a PDF and return the job the backend created for it. */
export async function uploadPdf(
  pdfFile: File,
  {
    checkPartsFirst = false,
    readOvernight = false,
  }: { checkPartsFirst?: boolean; readOvernight?: boolean } = {},
): Promise<JobResponse> {
  const { data, error } = await apiClient.POST('/api/v1/jobs', {
    body: { file: pdfFile, check_parts_first: checkPartsFirst, read_overnight: readOvernight },
    bodySerializer: formDataWithUpload,
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

/** Read one job: its state, page count and the status of each page. */
export async function fetchJob(jobId: string): Promise<JobResponse> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

/** Delete a job with its score, review and files. */
export async function deleteJob(jobId: string): Promise<void> {
  const { error } = await apiClient.DELETE('/api/v1/jobs/{job_id}', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type JobExport = {
  jobId: string
  exportFormat: ExportFormat
}

/**
 * Where the browser downloads a job's score as a file, for a plain link: the backend names the
 * file after the upload, so the browser saves it without loading it into the page.
 */
export function exportFileUrl({ jobId, exportFormat }: JobExport): string {
  const encodedJobId = encodeURIComponent(jobId)
  return `/api/v1/jobs/${encodedJobId}/export/${exportFormat}`
}

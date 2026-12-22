import { apiClient, type JobResponse } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'

/** List every job with the status of its pages, newest first. */
export async function fetchJobs(): Promise<JobResponse[]> {
  const { data, error } = await apiClient.GET('/api/v1/jobs')
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data.jobs
}

type UploadForm = { file: Blob; check_parts_first: boolean }

function formDataWithUpload({ file, check_parts_first }: UploadForm): FormData {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('check_parts_first', String(check_parts_first))
  return formData
}

/** Upload a PDF and return the job the backend created for it. */
export async function uploadPdf(
  pdfFile: File,
  { checkPartsFirst = false }: { checkPartsFirst?: boolean } = {},
): Promise<JobResponse> {
  const { data, error } = await apiClient.POST('/api/v1/jobs', {
<<<<<<< HEAD
    body: { file: pdfFile, check_parts_first: checkPartsFirst },
=======
    body: { file: pdfFile, check_parts_first: false },
>>>>>>> origin/main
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

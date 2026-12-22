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

function formDataWithPdf({ file }: { file: Blob }): FormData {
  const formData = new FormData()
  formData.append('file', file)
  return formData
}

/** Upload a PDF and return the job the backend created for it. */
export async function uploadPdf(pdfFile: File): Promise<JobResponse> {
  const { data, error } = await apiClient.POST('/api/v1/jobs', {
    body: { file: pdfFile },
    bodySerializer: formDataWithPdf,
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

import { apiClient, type PartSheetResponse } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'

/** The part sheets of a job, in upload order. */
export async function fetchPartSheets(jobId: string): Promise<PartSheetResponse[]> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/part-sheets', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data.part_sheets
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

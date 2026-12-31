/** Whose handwriting a piece is in, and what that writer is often misread on. */
import { apiClient } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'
import type { components } from './generatedSchema.ts'

export type WriterOverview = components['schemas']['WriterResponse']

export async function fetchWriter(jobId: string): Promise<WriterOverview> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/writer', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

export type WriterChange = {
  jobId: string
  writer: string
  checksHabits: boolean
}

/** Save the writer of a piece; a blank name is no writer. */
export async function saveWriter({ jobId, writer, checksHabits }: WriterChange): Promise<void> {
  const { error } = await apiClient.PUT('/api/v1/jobs/{job_id}/writer', {
    params: { path: { job_id: jobId } },
    body: { writer, checks_habits: checksHabits },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

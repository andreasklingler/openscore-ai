import { apiClient } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'
import type { components } from './generatedSchema.ts'
import type { NoteRemoval } from './noteShapes.ts'

export type BarAction = components['schemas']['BarAction']

/** Add a bar next to a note's bar, or remove that bar, in every part. */
export async function changeBars({
  jobId,
  elementId,
  scoreVersion,
  expected,
  action,
}: NoteRemoval & { action: BarAction }): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-bars', {
    params: { path: { job_id: jobId } },
    body: { element_id: elementId, score_version: scoreVersion, expected, action },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

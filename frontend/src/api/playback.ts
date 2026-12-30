import { apiClient } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'
import type { components } from './generatedSchema.ts'

/** A piece as it is played: its voice lines, with times in quarter notes. */
export type Playback = components['schemas']['PlaybackResponse']

export type PlayedLine = components['schemas']['PlayedLineResponse']

/** What sounds when in the current score of a job. */
export async function fetchPlayback(jobId: string): Promise<Playback> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/playback', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

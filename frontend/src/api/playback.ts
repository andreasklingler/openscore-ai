import { apiClient } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'
import type { components } from './generatedSchema.ts'

/** A piece as it is played: its voice lines, with times in quarter notes. */
export type Playback = components['schemas']['PlaybackResponse']

export type PlayedLine = components['schemas']['PlayedLineResponse']

/** What sounds when in the current score of a job, moved up or down by `semitones`. */
export async function fetchPlayback(jobId: string, semitones = 0): Promise<Playback> {
  // Nothing is added to the address for an unmoved piece.
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/playback', {
    params: { path: { job_id: jobId }, query: semitones === 0 ? {} : { semitones } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

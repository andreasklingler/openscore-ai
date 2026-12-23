import { apiClient, type JobResponse } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'
import type { components } from './generatedSchema.ts'

export type SurveyResponse = components['schemas']['SurveyResponse']
export type SurveyStaffResponse = components['schemas']['SurveyStaffResponse']
export type ReadingChoiceRequest = components['schemas']['ReadingChoiceRequest']
export type VoiceType = components['schemas']['VoiceType']
export type Instrument = components['schemas']['Instrument']
export type InstrumentKey = components['schemas']['InstrumentKey']
export type LyricsLanguage = components['schemas']['LyricsLanguage']

/** What the first look at the sheet found. */
export async function fetchSurvey(jobId: string): Promise<SurveyResponse> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/survey', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

type ConfirmedChoice = {
  jobId: string
  choice: ReadingChoiceRequest
}

/** Store the user's answers; the waiting job is then read with them. */
export async function confirmReadingChoice({
  jobId,
  choice,
}: ConfirmedChoice): Promise<JobResponse> {
  const { data, error } = await apiClient.POST('/api/v1/jobs/{job_id}/reading-choice', {
    params: { path: { job_id: jobId } },
    body: choice,
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

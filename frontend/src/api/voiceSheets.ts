import { apiClient, type InstrumentChoice, type VoiceResponse } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'

/** The voices of a job's score, in score order. */
export async function fetchVoices(jobId: string): Promise<VoiceResponse[]> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/voices', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

/** How voice sheets are printed; the names are the query parameters of the backend. */
export type VoiceSheetOptions = {
  combine_long_rests: boolean
  turn_pages_at_rests: boolean
  put_shared_staff_on_one_sheet: boolean
  semitones: number
}

function optionParameters(options: VoiceSheetOptions): URLSearchParams {
  return new URLSearchParams(Object.entries(options).map(([name, value]) => [name, String(value)]))
}

/** One more sheet: a voice written for another instrument. */
export type InstrumentSheet = {
  partId: string
  instrument: InstrumentChoice
}

export type VoiceSheetArchiveRequest = {
  jobId: string
  partIds: readonly string[]
  options: VoiceSheetOptions
  instrumentSheet: InstrumentSheet | null
}

/** Where the browser downloads the chosen voices' sheets as one ZIP file, for a plain link. */
export function voiceSheetArchiveUrl({
  jobId,
  partIds,
  options,
  instrumentSheet,
}: VoiceSheetArchiveRequest) {
  const parameters = optionParameters(options)
  for (const partId of partIds) {
    parameters.append('part_id', partId)
  }
  if (instrumentSheet !== null) {
    parameters.append('instrument_part_id', instrumentSheet.partId)
    parameters.append('instrument', instrumentSheet.instrument)
  }
  return `/api/v1/jobs/${encodeURIComponent(jobId)}/voice-sheets?${parameters.toString()}`
}

export type VoiceSheetRequest = {
  jobId: string
  partId: string
  options: VoiceSheetOptions
}

/** Where the browser shows the sheet one voice is on. */
export function voiceSheetUrl({ jobId, partId, options }: VoiceSheetRequest) {
  const path = `/api/v1/jobs/${encodeURIComponent(jobId)}/voice-sheets`
  return `${path}/${encodeURIComponent(partId)}?${optionParameters(options).toString()}`
}

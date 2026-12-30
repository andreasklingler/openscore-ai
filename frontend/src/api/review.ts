import type { components } from './generatedSchema.ts'
import {
  apiClient,
  type DecisionKind,
  type JobResponse,
  type ReviewStateResponse,
} from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'

/** The review of a job: its current score version and its open issues in review order. */
export async function fetchReviewState(jobId: string): Promise<ReviewStateResponse> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/review', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

export type ScoreVersionOfJob = {
  jobId: string
  scoreVersion: number
}

/** One score version of a job as MusicXML text, for rendering. */
export async function fetchScoreMusicXml({
  jobId,
  scoreVersion,
}: ScoreVersionOfJob): Promise<string> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/score.musicxml', {
    params: { path: { job_id: jobId }, query: { version: scoreVersion } },
    parseAs: 'text',
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

export type NotePlace = components['schemas']['NotePlaceResponse']

/** Where each note and rest of one score version is on the uploaded pages. */
export async function fetchNotePlaces({
  jobId,
  scoreVersion,
}: ScoreVersionOfJob): Promise<NotePlace[]> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/note-places', {
    params: { path: { job_id: jobId }, query: { version: scoreVersion } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data.notes
}

export type NoteReading = NotePlace['reading']

export type NoteCorrection = {
  jobId: string
  elementId: string
  /** The score version the user looked at. */
  scoreVersion: number
  /** What the note said before; the backend refuses the correction if it says something else. */
  expected: NoteReading
  replacement: NoteReading
}

/** Change what one note or rest says, as the next score version. */
export async function correctNote({
  jobId,
  elementId,
  scoreVersion,
  expected,
  replacement,
}: NoteCorrection): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-corrections', {
    params: { path: { job_id: jobId } },
    body: { element_id: elementId, score_version: scoreVersion, expected, replacement },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

/** The change that was taken back, with what redo needs to make it again. */
export type UndoneNote =
  | components['schemas']['UndoneReplacementResponse']
  | components['schemas']['UndoneRemovalResponse']
  | components['schemas']['UndoneInsertionResponse']
  | components['schemas']['UndoneMarkResponse']
  | components['schemas']['UndoneSyllableResponse']
  | components['schemas']['UndoneArticulationsResponse']
  | components['schemas']['UndoneDynamicResponse']
  | components['schemas']['UndoneWordsResponse']
  | components['schemas']['UndoneRepeatSignsResponse']
  | components['schemas']['UndoneTimeSignatureResponse']
  | components['schemas']['UndoneKeySignatureResponse']
  | components['schemas']['UndoneBarChangeResponse']
  | components['schemas']['UndoneSpannerResponse']
  | components['schemas']['UndoneChordNoteResponse']

/** What an undo took back; a put back bar has no redo. */
export type UndoneChange = UndoneNote | components['schemas']['UndonePutBackResponse']

export type HistoryEntry = components['schemas']['HistoryEntryResponse']
export type BarChange = components['schemas']['BarChangeResponse']

/** The latest changes of the score, newest first. */
export async function fetchHistory(jobId: string): Promise<HistoryEntry[]> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/history', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data.entries
}

/** Take back the user's last correction, as the next score version. */
export async function undoNoteCorrection({
  jobId,
  scoreVersion,
}: {
  jobId: string
  scoreVersion: number
}): Promise<UndoneChange> {
  const { data, error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-corrections/undo', {
    params: { path: { job_id: jobId } },
    body: { score_version: scoreVersion },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

export type PageOfJob = {
  jobId: string
  pageNumber: number
}

/** Where the browser loads the PNG image of one page, for an `<img>` element. */
export function pageImageUrl({ jobId, pageNumber }: PageOfJob): string {
  const encodedJobId = encodeURIComponent(jobId)
  return `/api/v1/jobs/${encodedJobId}/pages/${pageNumber}/image`
}

export type IssueDecision = {
  jobId: string
  issueId: string
  kind: DecisionKind
  /** The score version the user looked at; the backend refuses a decision on an older one. */
  scoreVersion: number
  /** Which of the other offered fixes to accept, from 1; left out for the suggested one. */
  fixIndex?: number
}

/** Accept or keep one open issue; returns the review after the decision. */
export async function decideIssue({
  jobId,
  issueId,
  kind,
  scoreVersion,
  fixIndex,
}: IssueDecision): Promise<ReviewStateResponse> {
  const { data, error } = await apiClient.POST('/api/v1/jobs/{job_id}/decisions', {
    params: { path: { job_id: jobId } },
    body: { issue_id: issueId, kind, score_version: scoreVersion, fix_index: fixIndex },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

/** Queue a failed page to be read again; returns the job, which is `retrying_page` until done. */
export async function retryPage({ jobId, pageNumber }: PageOfJob): Promise<JobResponse> {
  const { data, error } = await apiClient.POST('/api/v1/jobs/{job_id}/pages/{page_number}/retry', {
    params: { path: { job_id: jobId, page_number: pageNumber } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

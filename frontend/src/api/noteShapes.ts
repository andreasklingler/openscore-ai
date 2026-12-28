/** Removing and inserting notes of a score under review. */
import { apiClient } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'
import type { NoteCorrection, NoteReading } from './review.ts'

export type NoteRemoval = Omit<NoteCorrection, 'replacement'>

/** Take one note or rest out, as the next score version. */
export async function removeNote({
  jobId,
  elementId,
  scoreVersion,
  expected,
}: NoteRemoval): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-removals', {
    params: { path: { job_id: jobId } },
    body: { element_id: elementId, score_version: scoreVersion, expected },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type NoteInsertion = NoteRemoval & { content: NoteReading }

/** Add a note or rest after one, as the next score version. */
export async function insertNote({
  jobId,
  elementId,
  scoreVersion,
  expected,
  content,
}: NoteInsertion): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-insertions', {
    params: { path: { job_id: jobId } },
    body: { element_id: elementId, score_version: scoreVersion, expected, content },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

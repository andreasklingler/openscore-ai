/** Removing, inserting and marking notes, setting their marks and putting bars back. */
import { apiClient } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'
import type { NoteCorrection, NotePlace, NoteReading } from './review.ts'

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

type Pitch = Extract<NoteReading, { kind: 'note' }>['pitch']

export type ChordNote = NoteRemoval & { pitch: Pitch }

/** Add a note to sound together with one, as the next score version. */
export async function addChordNote({
  jobId,
  elementId,
  scoreVersion,
  expected,
  pitch,
}: ChordNote): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/chord-notes', {
    params: { path: { job_id: jobId } },
    body: { element_id: elementId, score_version: scoreVersion, expected, pitch },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

/** Mark a note as wrong on the sheet itself; what was written stays. */
export async function markSheetMistake({
  jobId,
  elementId,
  scoreVersion,
  expected,
}: NoteRemoval): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/sheet-mistakes', {
    params: { path: { job_id: jobId } },
    body: { element_id: elementId, score_version: scoreVersion, expected },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export async function fetchSheetMistakes(jobId: string): Promise<string[]> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/sheet-mistakes', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data.element_ids
}

export type SyllableChange = NoteRemoval & {
  verseNumber: number
  expectedSyllable: string
  syllable: string
}

/** Set the syllable of a note, written with its hyphens; empty removes it. */
export async function setSyllable({
  jobId,
  elementId,
  scoreVersion,
  expected,
  verseNumber,
  expectedSyllable,
  syllable,
}: SyllableChange): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-syllables', {
    params: { path: { job_id: jobId } },
    body: {
      element_id: elementId,
      score_version: scoreVersion,
      expected,
      verse_number: verseNumber,
      expected_syllable: expectedSyllable,
      syllable,
    },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type Articulation = NotePlace['articulations'][number]

export type ArticulationChange = NoteRemoval & {
  expectedArticulations: Articulation[]
  articulations: Articulation[]
}

/** Set the articulations of a note; of a rest, only a fermata. */
export async function setArticulations({
  jobId,
  elementId,
  scoreVersion,
  expected,
  expectedArticulations,
  articulations,
}: ArticulationChange): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-articulations', {
    params: { path: { job_id: jobId } },
    body: {
      element_id: elementId,
      score_version: scoreVersion,
      expected,
      expected_articulations: expectedArticulations,
      articulations,
    },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type BarPutBack = {
  jobId: string
  voiceId: string
  /** The change to take back: the bar becomes what it was just before it. */
  changedInVersion: number
  scoreVersion: number
}

/** Make one bar of one voice what it was before a change, as the next score version. */
export async function putBarBack({
  jobId,
  voiceId,
  changedInVersion,
  scoreVersion,
}: BarPutBack): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/history/put-back', {
    params: { path: { job_id: jobId } },
    body: { voice_id: voiceId, changed_in_version: changedInVersion, score_version: scoreVersion },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

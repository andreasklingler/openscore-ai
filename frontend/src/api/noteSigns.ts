/** The signs beside the notes: dynamics, words, slurs and hairpins. */
import { apiClient } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'
import type { NoteRemoval } from './noteShapes.ts'
import type { NotePlace } from './review.ts'

export type Dynamic = NonNullable<NotePlace['dynamic']>

export type DynamicChange = NoteRemoval & {
  expectedDynamic: Dynamic | null
  dynamic: Dynamic | null
}

/** Set the dynamic where a note or rest stands; null removes it. */
export async function setDynamic({
  jobId,
  elementId,
  scoreVersion,
  expected,
  expectedDynamic,
  dynamic,
}: DynamicChange): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-dynamics', {
    params: { path: { job_id: jobId } },
    body: {
      element_id: elementId,
      score_version: scoreVersion,
      expected,
      expected_dynamic: expectedDynamic,
      dynamic,
    },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type WordsChange = NoteRemoval & {
  expectedWords: string
  words: string
}

/** Set the tempo or other words where a note or rest stands; empty words remove them. */
export async function setWords({
  jobId,
  elementId,
  scoreVersion,
  expected,
  expectedWords,
  words,
}: WordsChange): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-words', {
    params: { path: { job_id: jobId } },
    body: {
      element_id: elementId,
      score_version: scoreVersion,
      expected,
      expected_words: expectedWords,
      words,
    },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type RepeatSigns = NotePlace['repeat_marks']

export type RepeatChange = NoteRemoval & {
  expectedSigns: RepeatSigns
  signs: RepeatSigns
}

/** Set the repeat signs and ending of a note's bar, in every part. */
export async function setRepeatSigns({
  jobId,
  elementId,
  scoreVersion,
  expected,
  expectedSigns,
  signs,
}: RepeatChange): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-repeat-signs', {
    params: { path: { job_id: jobId } },
    body: {
      element_id: elementId,
      score_version: scoreVersion,
      expected,
      expected_repeat_marks: expectedSigns,
      repeat_marks: signs,
    },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type TimeSignature = NonNullable<NotePlace['time_signature']>

export type TimeSignatureChange = NoteRemoval & {
  expectedTimeSignature: TimeSignature | null
  timeSignature: TimeSignature
}

/** Set the time signature from a note's bar to the next one written there, in every part. */
export async function setTimeSignature({
  jobId,
  elementId,
  scoreVersion,
  expected,
  expectedTimeSignature,
  timeSignature,
}: TimeSignatureChange): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-time-signature', {
    params: { path: { job_id: jobId } },
    body: {
      element_id: elementId,
      score_version: scoreVersion,
      expected,
      expected_time_signature: expectedTimeSignature,
      time_signature: timeSignature,
    },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type KeySignatureChange = NoteRemoval & {
  expectedFifths: number | null
  fifths: number
}

/** Set the key from a note's bar, in every part; the notes follow it. */
export async function setKeySignature({
  jobId,
  elementId,
  scoreVersion,
  expected,
  expectedFifths,
  fifths,
}: KeySignatureChange): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-key-signature', {
    params: { path: { job_id: jobId } },
    body: {
      element_id: elementId,
      score_version: scoreVersion,
      expected,
      expected_key_fifths: expectedFifths,
      key_fifths: fifths,
    },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type SpannerKind = NotePlace['spanners'][number]['kind']

export type SpannerChange = NoteRemoval & {
  spannerKind: SpannerKind
  expectedEndElementId: string | null
  endElementId: string | null
}

/** Set where the slur or hairpin that starts at a note ends; null removes it. */
export async function setSpanner({
  jobId,
  elementId,
  scoreVersion,
  expected,
  spannerKind,
  expectedEndElementId,
  endElementId,
}: SpannerChange): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/note-spanners', {
    params: { path: { job_id: jobId } },
    body: {
      element_id: elementId,
      score_version: scoreVersion,
      expected,
      spanner_kind: spannerKind,
      expected_end_element_id: expectedEndElementId,
      end_element_id: endElementId,
    },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

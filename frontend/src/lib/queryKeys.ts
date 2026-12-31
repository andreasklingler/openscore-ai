import type { ScoreVersionOfJob } from '../api/review.ts'

export const JOBS_QUERY_KEY = ['jobs'] as const

export const LIBRARY_QUERY_KEY = ['library'] as const

export function jobQueryKey(jobId: string) {
  return ['jobs', jobId] as const
}

export function reviewStateQueryKey(jobId: string) {
  return ['jobs', jobId, 'review'] as const
}

export function notePlacesQueryKey({
  jobId,
  scoreVersion,
  aiRevision,
}: ScoreVersionOfJob & { aiRevision: string }) {
  return ['jobs', jobId, 'score', scoreVersion, aiRevision, 'note-places'] as const
}

export function renderedScoreQueryKey({
  jobId,
  scoreVersion,
  aiRevision,
}: ScoreVersionOfJob & { aiRevision: string }) {
  return ['jobs', jobId, 'score', scoreVersion, aiRevision, 'svg'] as const
}

/** What the piece sounds like; every change of the score fetches it again. */
export function playbackQueryKey({
  jobId,
  scoreVersion,
  aiRevision,
}: ScoreVersionOfJob & { aiRevision: string }) {
  return ['jobs', jobId, 'score', scoreVersion, aiRevision, 'playback'] as const
}

/** The voices a practice track can be made for. */
export function practiceVoicesQueryKey(jobId: string) {
  return ['jobs', jobId, 'practice-voices'] as const
}

export function sheetMistakesQueryKey({ jobId, scoreVersion }: ScoreVersionOfJob) {
  return ['sheetMistakes', jobId, scoreVersion] as const
}

/** Under the score version, so that every change fetches the history again. */
export function historyQueryKey({ jobId, scoreVersion }: ScoreVersionOfJob) {
  return ['jobs', jobId, 'score', scoreVersion, 'history'] as const
}

/** The checks of one score version; a changed score drops proposals, so it asks again. */
export function checksQueryKey({ jobId, scoreVersion }: ScoreVersionOfJob) {
  return ['jobs', jobId, 'score', scoreVersion, 'checks'] as const
}

export function checkEstimateQueryKey({ jobId, scoreVersion }: ScoreVersionOfJob) {
  return ['jobs', jobId, 'score', scoreVersion, 'check-estimate'] as const
}

export function partSheetsQueryKey(jobId: string) {
  return ['partSheets', jobId] as const
}

export function scanPlacementsQueryKey(jobId: string) {
  return ['scanPlacement', jobId] as const
}

export function voicesQueryKey(jobId: string) {
  return ['jobs', jobId, 'voices'] as const
}

export function transpositionQueryKey({ jobId, semitones }: { jobId: string; semitones: number }) {
  return ['jobs', jobId, 'transposition', semitones] as const
}

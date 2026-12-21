import type { ScoreVersionOfJob } from '../../api/review.ts'

export function jobQueryKey(jobId: string) {
  return ['jobs', jobId] as const
}

export function reviewStateQueryKey(jobId: string) {
  return ['jobs', jobId, 'review'] as const
}

export function renderedScoreQueryKey({ jobId, scoreVersion }: ScoreVersionOfJob) {
  return ['jobs', jobId, 'score', scoreVersion, 'svg'] as const
}

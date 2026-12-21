export function jobQueryKey(jobId: string) {
  return ['jobs', jobId] as const
}

export function reviewStateQueryKey(jobId: string) {
  return ['jobs', jobId, 'review'] as const
}

/** `scoreVersion` is `undefined` while the review state, which names it, is still loading. */
export function renderedScoreQueryKey({
  jobId,
  scoreVersion,
}: {
  jobId: string
  scoreVersion: number | undefined
}) {
  return ['jobs', jobId, 'score', scoreVersion, 'svg'] as const
}

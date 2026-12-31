import type { JobResponse } from '../../api/apiClient.ts'

/** A piece can be played once it has been read. */
export function isPlayable(job: JobResponse): boolean {
  return job.state === 'ready_for_review'
}

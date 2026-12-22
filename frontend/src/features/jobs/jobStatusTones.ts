import type { JobState, PageStatus } from '../../api/apiClient.ts'

/** The colours of a job's status badge. Spec: docs/spec/visual-design.md#status-tones */
export type JobStatusTone = 'progress' | 'waiting_for_user' | 'done' | 'failed'

// Records keyed by the generated union types: a new backend value fails `tsc` until it has a tone.

export const JOB_STATUS_TONES: Record<JobState, JobStatusTone> = {
  uploaded: 'progress',
  preparing: 'progress',
  surveying: 'progress',
  awaiting_choice: 'waiting_for_user',
  transcribing: 'progress',
  retrying_page: 'progress',
  ready_for_review: 'waiting_for_user',
  reviewed: 'done',
  failed: 'failed',
}

/** The look of a page chip: dashed while the page waits or is read, solid once settled. */
export type PageChipTone = 'waiting' | 'reading' | 'read' | 'failed'

export const PAGE_CHIP_TONES: Record<PageStatus, PageChipTone> = {
  pending: 'waiting',
  reading: 'reading',
  retry_queued: 'reading',
  ok: 'read',
  failed: 'failed',
}

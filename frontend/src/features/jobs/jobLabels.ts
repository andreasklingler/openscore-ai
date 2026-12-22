import type {
  JobFailureReason,
  JobState,
  PageFailureReason,
  PageStatus,
} from '../../api/apiClient.ts'

// Records keyed by the generated union types: a new backend value fails `tsc` until it has a label.

export const JOB_STATE_LABELS: Record<JobState, string> = {
  uploaded: 'Waiting to start',
  preparing: 'Preparing pages',
  surveying: 'Looking at the sheet',
  awaiting_choice: 'Waiting for you to check the parts',
  transcribing: 'Reading pages',
  ready_for_review: 'Ready for review',
  retrying_page: 'Retrying a page',
  reviewed: 'Reviewed',
  failed: 'Failed',
}

export const JOB_FAILURE_REASON_LABELS: Record<JobFailureReason, string> = {
  pdf_unreadable: 'The PDF could not be read.',
  all_pages_failed: 'No page could be read.',
  no_music_found: 'No music was found in the PDF.',
  internal_error: 'An unexpected error stopped the job.',
}

export const PAGE_STATUS_LABELS: Record<PageStatus, string> = {
  pending: 'Waiting',
  reading: 'Reading',
  ok: 'Read',
  failed: 'Failed',
  retry_queued: 'Retry queued',
}

export const PAGE_FAILURE_REASON_LABELS: Record<PageFailureReason, string> = {
  refused: 'the AI refused to read it',
  invalid_output: 'the AI answer was not valid',
  budget_exceeded: 'the token budget of this sheet ran out',
  provider_unavailable: 'the AI provider was unavailable',
  request_rejected: 'the AI provider rejected the request',
  output_truncated: 'the AI answer was cut off',
  worker_crashed: 'reading it crashed the worker several times',
  internal_error: 'an unexpected error stopped reading it again',
}

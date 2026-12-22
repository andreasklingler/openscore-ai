import type { JobResponse, JobState, PageStatus } from '../../api/apiClient.ts'

/** States in which the worker still changes the job, so the list keeps polling. */
const IN_PROGRESS_JOB_STATES: ReadonlySet<JobState> = new Set<JobState>([
  'uploaded',
  'preparing',
  'surveying',
  'transcribing',
  'retrying_page',
])

/** Page statuses after which the worker is done with a page. */
const FINISHED_PAGE_STATUSES: ReadonlySet<PageStatus> = new Set<PageStatus>(['ok', 'failed'])

export function isJobInProgress(job: JobResponse): boolean {
  if (job.state === 'awaiting_choice') {
    // Confirmed already: the worker picks the job up without the user doing more.
    return job.has_reading_choice
  }
  return IN_PROGRESS_JOB_STATES.has(job.state)
}

export function isAnyJobInProgress(jobs: readonly JobResponse[]): boolean {
  return jobs.some(isJobInProgress)
}

export type PageProgressSummary = {
  finishedPageCount: number
  pageCount: number
}

/** Count the pages the worker is done with. `null` while the PDF is still being prepared. */
export function summarizePageProgress(job: JobResponse): PageProgressSummary | null {
  if (job.page_count === null) {
    return null
  }
  const finishedPages = job.pages.filter((page) => FINISHED_PAGE_STATUSES.has(page.status))
  return { finishedPageCount: finishedPages.length, pageCount: job.page_count }
}

import type { JobResponse, PageStatus } from '../../api/apiClient.ts'

const STATUSES_OF_A_RETRIED_PAGE: ReadonlySet<PageStatus> = new Set(['retry_queued', 'reading'])

/** The pages a retry is reading again; none unless the job is `retrying_page`. */
export function pageNumbersBeingReadAgain(job: JobResponse): number[] {
  if (job.state !== 'retrying_page') {
    return []
  }
  return job.pages
    .filter((page) => STATUSES_OF_A_RETRIED_PAGE.has(page.status))
    .map((page) => page.page_number)
}

/** "Page 3 is being read again." for the notice on the review screen. */
export function describePagesBeingReadAgain(pageNumbers: readonly number[]): string {
  if (pageNumbers.length === 1) {
    return `Page ${pageNumbers[0]} is being read again.`
  }
  return `Pages ${pageNumbers.join(', ')} are being read again.`
}

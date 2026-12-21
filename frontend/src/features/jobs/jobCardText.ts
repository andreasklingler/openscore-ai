import type { JobResponse } from '../../api/apiClient.ts'
import { summarizePageProgress } from './jobProgress.ts'

const UPLOAD_TIME_FORMAT: Intl.DateTimeFormatOptions = { dateStyle: 'medium', timeStyle: 'short' }

/** The upload time in the browser's locale, with date and time but no seconds. */
export function formatUploadTime(createdAt: string): string {
  return new Date(createdAt).toLocaleString(undefined, UPLOAD_TIME_FORMAT)
}

function describePageCount(pageCount: number): string {
  return pageCount === 1 ? '1 page' : `${pageCount} pages`
}

/** The line under the file name, e.g. "2 pages · uploaded 20 Dec 2026, 13:00". */
export function describeUploadDetails(job: JobResponse): string {
  const uploadedText = `uploaded ${formatUploadTime(job.created_at)}`
  if (job.page_count === null) {
    return uploadedText
  }
  return `${describePageCount(job.page_count)} · ${uploadedText}`
}

/**
 * The progress text of a job in progress: "1 of 3 pages done", or "Counting pages…" while the PDF
 * is still being prepared. Only meant for jobs in progress: a job that failed before its pages
 * were counted would also read "Counting pages…".
 */
export function describePageProgress(job: JobResponse): string {
  const progressSummary = summarizePageProgress(job)
  if (progressSummary === null) {
    return 'Counting pages…'
  }
  return `${progressSummary.finishedPageCount} of ${progressSummary.pageCount} pages done`
}

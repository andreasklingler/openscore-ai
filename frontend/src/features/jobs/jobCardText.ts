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

function describeColouredNotesLeft(count: number): string {
  return count === 1 ? '1 coloured note left' : `${count} coloured notes left`
}

/**
 * Where the piece stands, e.g. "2 scans · 3 coloured notes left · changed 20 Dec 2026, 13:00".
 * The notes are left out until the score was checked for the first time.
 */
export function describePieceState(job: JobResponse): string {
  const scanText = job.scan_count === 1 ? '1 scan' : `${job.scan_count} scans`
  const changedText = `changed ${formatUploadTime(job.last_changed_at)}`
  if (job.coloured_note_count === null) {
    return `${scanText} · ${changedText}`
  }
  return `${scanText} · ${describeColouredNotesLeft(job.coloured_note_count)} · ${changedText}`
}

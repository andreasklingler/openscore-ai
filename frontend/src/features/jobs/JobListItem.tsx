import type { JobResponse } from '../../api/apiClient.ts'
import { JOB_FAILURE_REASON_LABELS, JOB_STATE_LABELS } from './jobLabels.ts'
import styles from './JobListItem.module.css'
import { isJobInProgress, summarizePageProgress } from './jobProgress.ts'
import { PageProgress } from './PageProgress.tsx'

type JobListItemProps = {
  job: JobResponse
}

/** The progress line, or `null` for a job that ended before its pages were counted. */
function describePageProgress(job: JobResponse): string | null {
  const progressSummary = summarizePageProgress(job)
  if (progressSummary !== null) {
    return `${progressSummary.finishedPageCount} of ${progressSummary.pageCount} pages done`
  }
  if (isJobInProgress(job)) {
    return 'Counting pages…'
  }
  return null
}

/** One uploaded PDF: its name, state, failure reason (if it failed) and its pages. */
export function JobListItem({ job }: JobListItemProps) {
  const pageProgressDescription = describePageProgress(job)
  return (
    <li className={styles.job}>
      <div className={styles.header}>
        <strong>{job.upload_file_name}</strong>
        <span>{JOB_STATE_LABELS[job.state]}</span>
      </div>
      {job.failure_reason !== null && (
        <p className={styles.failure}>{JOB_FAILURE_REASON_LABELS[job.failure_reason]}</p>
      )}
      {pageProgressDescription !== null && (
        <p className={styles.progress}>{pageProgressDescription}</p>
      )}
      <PageProgress pages={job.pages} />
    </li>
  )
}

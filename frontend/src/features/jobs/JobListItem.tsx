import type { JobResponse, JobState } from '../../api/apiClient.ts'
import { reviewPathOfJob } from '../review/reviewPath.ts'
import { ExportLinks } from '../export/ExportLinks.tsx'
import { JOB_FAILURE_REASON_LABELS, JOB_STATE_LABELS } from './jobLabels.ts'
import styles from './JobListItem.module.css'
import { isJobInProgress, summarizePageProgress } from './jobProgress.ts'
import { PageProgress } from './PageProgress.tsx'

const REVIEWABLE_JOB_STATES: ReadonlySet<JobState> = new Set(['ready_for_review', 'retrying_page'])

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

/**
 * One uploaded PDF: its name, state, failure reason (if it failed), its pages and, once it can
 * be reviewed, a link to the review screen; once reviewed, its download links.
 */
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
      {REVIEWABLE_JOB_STATES.has(job.state) && (
        <a className={styles.reviewLink} href={reviewPathOfJob(job.id)}>
          Review
        </a>
      )}
      {job.state === 'reviewed' && <ExportLinks jobId={job.id} />}
    </li>
  )
}

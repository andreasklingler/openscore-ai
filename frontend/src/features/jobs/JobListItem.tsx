import type { JobResponse } from '../../api/apiClient.ts'
import { JOB_FAILURE_REASON_LABELS, JOB_STATE_LABELS } from './jobLabels.ts'
import styles from './JobListItem.module.css'
import { summarizePageProgress } from './jobProgress.ts'
import { PageProgress } from './PageProgress.tsx'

type JobListItemProps = {
  job: JobResponse
}

function describePageProgress(job: JobResponse): string {
  const progressSummary = summarizePageProgress(job)
  if (progressSummary === null) {
    return 'Counting pages…'
  }
  return `${progressSummary.finishedPageCount} of ${progressSummary.pageCount} pages done`
}

/** One uploaded PDF: its name, state, failure reason (if it failed) and its pages. */
export function JobListItem({ job }: JobListItemProps) {
  return (
    <li className={styles.job}>
      <div className={styles.header}>
        <strong>{job.upload_file_name}</strong>
        <span>{JOB_STATE_LABELS[job.state]}</span>
      </div>
      {job.failure_reason !== null && (
        <p className={styles.failure}>{JOB_FAILURE_REASON_LABELS[job.failure_reason]}</p>
      )}
      <p className={styles.progress}>{describePageProgress(job)}</p>
      <PageProgress pages={job.pages} />
    </li>
  )
}

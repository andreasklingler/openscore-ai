import type { ReactNode } from 'react'

import type { JobResponse } from '../../api/apiClient.ts'
import { DeleteJob } from './DeleteJob.tsx'
import { isJobDeletable } from './jobDeletion.ts'
import { shownJobState } from './jobProgress.ts'
import { describeAiCost } from '../../lib/jobAiCostText.ts'
import { describePieceState, describeUploadDetails } from './jobCardText.ts'
import { JOB_FAILURE_REASON_LABELS } from '../../lib/jobLabels.ts'
import styles from './JobListItem.module.css'
import { JobDetails } from './JobDetails.tsx'
import { StatusBadge } from './StatusBadge.tsx'

type JobListItemProps = {
  job: JobResponse
  /** Shown on top instead of the file name. */
  heading?: ReactNode
}

/**
 * One piece as a card: its name, upload details, scans, coloured notes, last change and state; then either why it failed, or
 * its progress, its pages and the next actions (a link to the review screen, the downloads).
 * A job the worker is not busy with can be deleted.
 */
export function JobListItem({ job, heading }: JobListItemProps) {
  const aiCostText = describeAiCost(job)
  return (
    <li className={styles.card}>
      <div className={styles.header}>
        <div className={styles.title}>
          {heading ?? <span className={styles.fileName}>{job.upload_file_name}</span>}
          <span className={styles.details}>{describeUploadDetails(job)}</span>
          <span className={styles.details}>{describePieceState(job)}</span>
        </div>
        <StatusBadge jobState={shownJobState(job)} />
      </div>
      {job.failure_reason === null ? (
        <JobDetails job={job} />
      ) : (
        <p className={styles.failure}>{JOB_FAILURE_REASON_LABELS[job.failure_reason]}</p>
      )}
      {aiCostText !== null && <span className={styles.details}>{aiCostText}</span>}
      {isJobDeletable(job) && <DeleteJob job={job} />}
    </li>
  )
}

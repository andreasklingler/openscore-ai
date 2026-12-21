import type { JobResponse, JobState } from '../../api/apiClient.ts'
import { ButtonLink } from '../../components/ButtonLink.tsx'
import { ExportLinks } from '../export/ExportLinks.tsx'
import { reviewPathOfJob } from '../review/reviewPath.ts'
import { describeUploadDetails } from './jobCardText.ts'
import { JOB_FAILURE_REASON_LABELS } from './jobLabels.ts'
import styles from './JobListItem.module.css'
import { isJobInProgress } from './jobProgress.ts'
import { JobProgress } from './JobProgress.tsx'
import { PageProgress } from './PageProgress.tsx'
import { StatusBadge } from './StatusBadge.tsx'

const REVIEWABLE_JOB_STATES: ReadonlySet<JobState> = new Set(['ready_for_review', 'retrying_page'])

type JobListItemProps = {
  job: JobResponse
}

/** Progress, pages and the next action of a job that has not failed. */
function JobDetails({ job }: JobListItemProps) {
  return (
    <>
      {isJobInProgress(job) && <JobProgress job={job} />}
      {job.pages.length > 0 && <PageProgress pages={job.pages} />}
      {REVIEWABLE_JOB_STATES.has(job.state) && (
        <div>
          <ButtonLink variant="primary" href={reviewPathOfJob(job.id)}>
            Review
          </ButtonLink>
        </div>
      )}
      {job.state === 'reviewed' && <ExportLinks jobId={job.id} />}
    </>
  )
}

/**
 * One uploaded PDF as a card: its name, upload details and state; then either why it failed, or
 * its progress, its pages and the next action (a link to the review screen, or the downloads).
 */
export function JobListItem({ job }: JobListItemProps) {
  return (
    <li className={styles.card}>
      <div className={styles.header}>
        <div className={styles.title}>
          <span className={styles.fileName}>{job.upload_file_name}</span>
          <span className={styles.details}>{describeUploadDetails(job)}</span>
        </div>
        <StatusBadge jobState={job.state} />
      </div>
      {job.failure_reason === null ? (
        <JobDetails job={job} />
      ) : (
        <p className={styles.failure}>{JOB_FAILURE_REASON_LABELS[job.failure_reason]}</p>
      )}
    </li>
  )
}

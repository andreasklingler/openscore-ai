import type { ReactNode } from 'react'

import type { JobResponse } from '../../api/apiClient.ts'
import { Notice } from '../../components/Notice.tsx'
import { JobListItem } from './JobListItem.tsx'
import styles from './JobList.module.css'
import { useJobs } from './useJobs.ts'

type JobListProps = {
  /** Which of the pieces to show; all of them without it. */
  selectJobs?: (jobs: JobResponse[]) => JobResponse[]
  /** What a card says on top instead of the file name. */
  renderHeading?: (job: JobResponse) => ReactNode
}

const LOAD_FAILURE_MESSAGE = 'The pieces could not be loaded. Check that the backend is running.'

/**
 * All pieces, newest first, with live page progress. A failed poll keeps the last list
 * on screen and shows the error above it.
 */
export function JobList({ selectJobs, renderHeading }: JobListProps) {
  const jobsQuery = useJobs()

  if (jobsQuery.isPending) {
    return <p className={styles.message}>Loading pieces…</p>
  }
  const jobs = jobsQuery.data ?? []
  const shownJobs = selectJobs === undefined ? jobs : selectJobs(jobs)
  return (
    <>
      {jobsQuery.isError && (
        <Notice tone="error" role="alert">
          {LOAD_FAILURE_MESSAGE}
        </Notice>
      )}
      {jobsQuery.isSuccess && jobs.length === 0 && <p className={styles.message}>No pieces yet.</p>}
      {jobs.length > 0 && shownJobs.length === 0 && (
        <p className={styles.message}>No piece matches.</p>
      )}
      {shownJobs.length > 0 && (
        <ul className={styles.jobs} aria-label="Pieces">
          {shownJobs.map((job) => (
            <JobListItem key={job.id} job={job} heading={renderHeading?.(job)} />
          ))}
        </ul>
      )}
    </>
  )
}

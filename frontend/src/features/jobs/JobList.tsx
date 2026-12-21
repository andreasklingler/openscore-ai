import { Notice } from '../../components/Notice.tsx'
import { JobListItem } from './JobListItem.tsx'
import styles from './JobList.module.css'
import { useJobs } from './useJobs.ts'

const LOAD_FAILURE_MESSAGE = 'The uploads could not be loaded. Check that the backend is running.'

/**
 * All uploaded PDFs, newest first, with live page progress. A failed poll keeps the last list
 * on screen and shows the error above it.
 */
export function JobList() {
  const jobsQuery = useJobs()

  if (jobsQuery.isPending) {
    return <p className={styles.message}>Loading uploads…</p>
  }
  const jobs = jobsQuery.data ?? []
  return (
    <>
      {jobsQuery.isError && (
        <Notice tone="error" role="alert">
          {LOAD_FAILURE_MESSAGE}
        </Notice>
      )}
      {jobsQuery.isSuccess && jobs.length === 0 && (
        <p className={styles.message}>No uploads yet.</p>
      )}
      {jobs.length > 0 && (
        <ul className={styles.jobs} aria-label="Uploads">
          {jobs.map((job) => (
            <JobListItem key={job.id} job={job} />
          ))}
        </ul>
      )}
    </>
  )
}

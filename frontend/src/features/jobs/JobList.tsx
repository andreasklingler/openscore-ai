import { JobListItem } from './JobListItem.tsx'
import styles from './JobList.module.css'
import { useJobs } from './useJobs.ts'

/** All uploaded PDFs, newest first, with live page progress. */
export function JobList() {
  const jobsQuery = useJobs()

  if (jobsQuery.isPending) {
    return <p>Loading uploads…</p>
  }
  if (jobsQuery.isError) {
    return <p role="alert">The uploads could not be loaded. Check that the backend is running.</p>
  }
  if (jobsQuery.data.length === 0) {
    return <p>No uploads yet.</p>
  }
  return (
    <ul className={styles.jobs} aria-label="Uploads">
      {jobsQuery.data.map((job) => (
        <JobListItem key={job.id} job={job} />
      ))}
    </ul>
  )
}

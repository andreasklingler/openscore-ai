import type { JobResponse } from '../../api/apiClient.ts'
import { ProgressBar } from '../../components/ProgressBar.tsx'
import { describePageProgress } from './jobCardText.ts'
import styles from './JobProgress.module.css'
import { summarizePageProgress } from './jobProgress.ts'

type JobProgressProps = {
  job: JobResponse
}

/** The progress text of a job in progress, with a bar beside it once the page count is known. */
export function JobProgress({ job }: JobProgressProps) {
  const progressSummary = summarizePageProgress(job)
  return (
    <div className={styles.progress}>
      <p className={styles.text}>{describePageProgress(job)}</p>
      {progressSummary !== null && (
        <div className={styles.bar}>
          <ProgressBar
            doneCount={progressSummary.finishedPageCount}
            totalCount={progressSummary.pageCount}
          />
        </div>
      )}
    </div>
  )
}

import type { JobResponse, JobState } from '../../api/apiClient.ts'
import { ButtonLink } from '../../components/ButtonLink.tsx'
import { confirmPathOfJob } from '../confirm/confirmPath.ts'
import { ExportLinks } from '../export/ExportLinks.tsx'
import { PartSheets } from '../partSheets/PartSheets.tsx'
import { reviewPathOfJob } from '../review/reviewPath.ts'
import { isJobInProgress } from './jobProgress.ts'
import { JobProgress } from './JobProgress.tsx'
import { PageProgress } from './PageProgress.tsx'

const DOWNLOADABLE_JOB_STATES: ReadonlySet<JobState> = new Set(['ready_for_review', 'reviewed'])
const REVIEWABLE_JOB_STATES: ReadonlySet<JobState> = new Set(['ready_for_review', 'retrying_page'])

type JobDetailsProps = {
  job: JobResponse
}

/** Progress, pages and the next action (review, downloads) of a job that has not failed. */
export function JobDetails({ job }: JobDetailsProps) {
  return (
    <>
      {isJobInProgress(job) && <JobProgress job={job} />}
      {job.pages.length > 0 && <PageProgress pages={job.pages} />}
      {job.state === 'awaiting_choice' && !job.has_reading_choice && (
        <div>
          <ButtonLink variant="primary" href={confirmPathOfJob(job.id)}>
            Check parts
          </ButtonLink>
        </div>
      )}
      {REVIEWABLE_JOB_STATES.has(job.state) && (
        <div>
          <ButtonLink variant="primary" href={reviewPathOfJob(job.id)}>
            Review
          </ButtonLink>
        </div>
      )}
      {REVIEWABLE_JOB_STATES.has(job.state) && <PartSheets jobId={job.id} />}
      {DOWNLOADABLE_JOB_STATES.has(job.state) && <ExportLinks jobId={job.id} />}
    </>
  )
}

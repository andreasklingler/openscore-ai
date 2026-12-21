import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { Notice } from '../../components/Notice.tsx'
import { FinishedReview } from './FinishedReview.tsx'
import { ReviewWorkspace } from './ReviewWorkspace.tsx'

type ReviewBodyProps = {
  job: JobResponse | undefined
  reviewState: ReviewStateResponse | undefined
  loadError: Error | null
}

function describeLoadError(loadError: Error): string {
  return `The review could not be loaded: ${loadError.message}`
}

function LoadErrorNotice({ loadError }: { loadError: Error }) {
  return (
    <Notice tone="error" role="alert">
      {describeLoadError(loadError)}
    </Notice>
  )
}

/**
 * The workspace once the job and its review are loaded, otherwise the load error or a loading
 * line. A failed poll keeps the last workspace on screen and shows the error above it. A
 * finished review shows its downloads instead.
 */
export function ReviewBody({ job, reviewState, loadError }: ReviewBodyProps) {
  if (job?.state === 'reviewed') {
    return <FinishedReview jobId={job.id} />
  }
  if (job !== undefined && reviewState !== undefined) {
    return (
      <>
        {loadError !== null && <LoadErrorNotice loadError={loadError} />}
        <ReviewWorkspace job={job} reviewState={reviewState} />
      </>
    )
  }
  if (loadError !== null) {
    return <LoadErrorNotice loadError={loadError} />
  }
  return <p>Loading the review…</p>
}

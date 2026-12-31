import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { Notice } from '../../components/Notice.tsx'
import {
  describePagesBeingReadAgain,
  pageNumbersBeingReadAgain,
} from '../review/pagesBeingReadAgain.ts'
import { ReviewWorkspace } from './ReviewWorkspace.tsx'

type ReviewBodyProps = {
  job: JobResponse | undefined
  reviewState: ReviewStateResponse | undefined
  loadError: Error | null
}

function describeLoadError(loadError: Error): string {
  return `The review could not be loaded: ${loadError.message}`
}

/** What the server is still working on. */
function ProgressNotices({
  job,
  reviewState,
}: {
  job: JobResponse
  reviewState: ReviewStateResponse
}) {
  const retriedPageNumbers = pageNumbersBeingReadAgain(job)
  return (
    <>
      {retriedPageNumbers.length > 0 && (
        <Notice tone="info" role="status">
          {describePagesBeingReadAgain(retriedPageNumbers)}
        </Notice>
      )}
      {reviewState.is_checking_part_sheets && (
        <Notice tone="info" role="status">
          The AI is checking a part sheet against the score. Some issues may still disappear.
        </Notice>
      )}
      {reviewState.is_rechecking && (
        <Notice tone="info" role="status">
          The score is still being checked. Suggestions and some issues come back when it is done.
        </Notice>
      )}
    </>
  )
}

/**
 * The workspace once the job and its review are loaded, otherwise the load error or a loading
 * line. A failed poll keeps the last workspace on screen and shows the error above it.
 */
export function ReviewBody({ job, reviewState, loadError }: ReviewBodyProps) {
  if (job !== undefined && reviewState !== undefined) {
    return (
      <>
        {loadError !== null && (
          <Notice tone="error" role="alert">
            {describeLoadError(loadError)}
          </Notice>
        )}
        <ProgressNotices job={job} reviewState={reviewState} />
        <ReviewWorkspace job={job} reviewState={reviewState} />
      </>
    )
  }
  if (loadError !== null) {
    return (
      <Notice tone="error" role="alert">
        {describeLoadError(loadError)}
      </Notice>
    )
  }
  return <p>Loading the review…</p>
}

import { ReviewBody } from './ReviewBody.tsx'
import styles from './ReviewPage.module.css'
import { useReviewedJob, useReviewState } from './useReviewData.ts'

type ReviewPageProps = {
  jobId: string
}

function reviewHeading(uploadFileName: string | undefined): string {
  if (uploadFileName === undefined) {
    return 'Review'
  }
  return `Review ${uploadFileName}`
}

/**
 * The review screen of one job: the page image with the issue's spot, the score drawn by
 * Verovio with the issue's note or measure, and the open issues to decide one by one.
 */
export function ReviewPage({ jobId }: ReviewPageProps) {
  const jobQuery = useReviewedJob(jobId)
  const isReviewFinished = jobQuery.data?.state === 'reviewed'
  // The review loads beside the job; for a job opened after finishing, its 409 is expected and
  // not shown, because a finished job shows its downloads instead.
  const reviewStateQuery = useReviewState({ jobId, isEnabled: !isReviewFinished })
  const loadError = jobQuery.error ?? reviewStateQuery.error

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <a href="/">Back to uploads</a>
        <h1>{reviewHeading(jobQuery.data?.upload_file_name)}</h1>
      </header>
      <ReviewBody job={jobQuery.data} reviewState={reviewStateQuery.data} loadError={loadError} />
    </div>
  )
}

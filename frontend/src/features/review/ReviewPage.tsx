import { AppHeader } from '../../components/AppHeader.tsx'
import { decidedIssueCounts } from './decidedIssues.ts'
import { DecidedProgress } from './DecidedProgress.tsx'
import { ReviewBody } from './ReviewBody.tsx'
import styles from './ReviewPage.module.css'
import { scoreMetadataLine } from './scoreMetadataLine.ts'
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
  // Only a loaded, unfinished review has a count; a stale one stays hidden after a load error.
  const reviewState = reviewStateQuery.data
  const showsDecidedProgress = reviewState !== undefined && loadError === null && !isReviewFinished
  // Read from the sheet by the AI: React renders it as plain text.
  const metadataLine = reviewState === undefined ? null : scoreMetadataLine(reviewState)

  return (
    <div className={styles.screen}>
      <AppHeader isWordmarkLink>
        <a href="/">Back to uploads</a>
        {/* Always there, so the back link stays left: the bar puts its last item on the right. */}
        <div>
          {showsDecidedProgress && <DecidedProgress counts={decidedIssueCounts(reviewState)} />}
        </div>
      </AppHeader>
      <main className={styles.page}>
        <div className={styles.titleRow}>
          <h1 className={styles.heading}>{reviewHeading(jobQuery.data?.upload_file_name)}</h1>
          {metadataLine !== null && <p className={styles.scoreMetadata}>{metadataLine}</p>}
        </div>
        <ReviewBody job={jobQuery.data} reviewState={reviewState} loadError={loadError} />
      </main>
    </div>
  )
}

import { ExportLinks } from '../export/ExportLinks.tsx'
import styles from './FinishedReview.module.css'

type FinishedReviewProps = {
  jobId: string
}

/** A finished review: it can't be changed any more, only downloaded. */
export function FinishedReview({ jobId }: FinishedReviewProps) {
  return (
    <section className={styles.finished} aria-label="Finished review">
      <p className={styles.message}>The review is finished. Download the score:</p>
      <ExportLinks jobId={jobId} />
    </section>
  )
}

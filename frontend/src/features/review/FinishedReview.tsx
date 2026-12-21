import { ExportLinks } from '../export/ExportLinks.tsx'

type FinishedReviewProps = {
  jobId: string
}

/** A finished review: it can't be changed any more, only downloaded. */
export function FinishedReview({ jobId }: FinishedReviewProps) {
  return (
    <section aria-label="Finished review">
      <p>The review is finished. Download the score:</p>
      <ExportLinks jobId={jobId} />
    </section>
  )
}

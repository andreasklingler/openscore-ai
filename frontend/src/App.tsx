import { ConfirmPage } from './features/confirm/ConfirmPage.tsx'
import { jobIdFromConfirmPath } from './features/confirm/confirmPath.ts'
import { jobIdFromReviewPath } from './features/review/reviewPath.ts'
import { ReviewPage } from './features/review/ReviewPage.tsx'
import { StartPage } from './StartPage.tsx'

/**
 * Show the page for the current address: `/jobs/<job id>/review` is the review screen of a job,
 * `/jobs/<job id>/check` the confirm step before reading, every other address the start page.
 * Links between them load the page anew.
 */
export function App() {
  const confirmedJobId = jobIdFromConfirmPath(window.location.pathname)
  if (confirmedJobId !== null) {
    return <ConfirmPage jobId={confirmedJobId} />
  }
  const reviewedJobId = jobIdFromReviewPath(window.location.pathname)
  if (reviewedJobId !== null) {
    return <ReviewPage jobId={reviewedJobId} />
  }
  return <StartPage />
}

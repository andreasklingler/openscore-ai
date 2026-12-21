import styles from './App.module.css'
import { jobIdFromReviewPath } from './features/review/reviewPath.ts'
import { ReviewPage } from './features/review/ReviewPage.tsx'
import { StartPage } from './StartPage.tsx'

/**
 * Show the page for the current address: `/jobs/<job id>/review` is the review screen of a job,
 * every other address the start page. Links between them load the page anew.
 */
export function App() {
  const reviewedJobId = jobIdFromReviewPath(window.location.pathname)
  if (reviewedJobId !== null) {
    return (
      <main className={styles.widePage}>
        <ReviewPage jobId={reviewedJobId} />
      </main>
    )
  }
  return <StartPage />
}

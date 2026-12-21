import styles from './App.module.css'
import { UploadPage } from './features/jobs/UploadPage.tsx'
import { jobIdFromReviewPath } from './features/review/reviewPath.ts'
import { ReviewPage } from './features/review/ReviewPage.tsx'
import { useBackendStatus } from './useBackendStatus.ts'

/** The start page: backend status, upload form and the list of uploads. */
function StartPage() {
  const backendStatus = useBackendStatus()

  return (
    <main className={styles.page}>
      <header>
        <h1>OpenScore AI</h1>
        <p>Read handwritten music sheets, review them with LLMs, export structured data.</p>
        <p>
          Backend status: <strong>{backendStatus}</strong>
        </p>
      </header>
      <UploadPage />
    </main>
  )
}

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

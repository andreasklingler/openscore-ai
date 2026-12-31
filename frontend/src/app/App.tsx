import { ConfirmPage } from '../features/confirm/ConfirmPage.tsx'
import { jobIdFromConfirmPath } from '../lib/confirmPath.ts'
import { jobIdFromReviewPath } from '../lib/reviewPath.ts'
import { ReviewPage } from '../features/piece/ReviewPage.tsx'
import { DownloadPage } from '../features/share/DownloadPage.tsx'
import { jobIdFromDownloadPath } from '../lib/downloadPath.ts'
import { StartPage } from './StartPage.tsx'

/**
 * Show the page for the current address: `/jobs/<job id>/review` is the review screen of a job,
 * `/jobs/<job id>/check` the confirm step before reading, `/jobs/<job id>/download` what can be
 * downloaded from it, every other address the start page.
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
  const downloadedJobId = jobIdFromDownloadPath(window.location.pathname)
  if (downloadedJobId !== null) {
    return <DownloadPage jobId={downloadedJobId} />
  }
  return <StartPage />
}

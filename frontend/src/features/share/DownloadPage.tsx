import { AppHeader } from '../../components/AppHeader.tsx'
import { reviewPathOfJob } from '../../lib/reviewPath.ts'
import { DownloadPanel } from './DownloadPanel.tsx'
import styles from './Share.module.css'

type DownloadPageProps = {
  jobId: string
}

/** The download screen of one piece. */
export function DownloadPage({ jobId }: DownloadPageProps) {
  return (
    <>
      <AppHeader isWordmarkLink>
        <a href={reviewPathOfJob(jobId)}>Back to the score</a>
      </AppHeader>
      <main className={styles.page}>
        <h1 className={styles.title}>Download</h1>
        <DownloadPanel jobId={jobId} />
      </main>
    </>
  )
}

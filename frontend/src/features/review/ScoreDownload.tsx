import { ExportLinks } from '../export/ExportLinks.tsx'
import { describeMissingPages } from './missingPages.ts'
import styles from './ScoreDownload.module.css'

type ScoreDownloadProps = {
  jobId: string
  failedPageNumbers: readonly number[]
}

/** Download the score as it is now. */
export function ScoreDownload({ jobId, failedPageNumbers }: ScoreDownloadProps) {
  return (
    <section className={styles.download} aria-label="Download">
      <p className={styles.note}>Download the score as it is now.</p>
      {failedPageNumbers.length > 0 && (
        <p className={styles.warning}>{describeMissingPages(failedPageNumbers)}</p>
      )}
      <ExportLinks jobId={jobId} />
    </section>
  )
}

import { ExportLinks } from '../export/ExportLinks.tsx'
import styles from './DownloadUnfinished.module.css'
import { describeMissingPages } from './finishWarning.ts'

type DownloadUnfinishedProps = {
  jobId: string
  failedPageNumbers: readonly number[]
}

/** Download the score as it is now, without finishing the review. */
export function DownloadUnfinished({ jobId, failedPageNumbers }: DownloadUnfinishedProps) {
  return (
    <section className={styles.download} aria-label="Download without finishing">
      <p className={styles.note}>
        Or download the score as it is now. The review stays open, and open issues stay as
        transcribed.
      </p>
      {failedPageNumbers.length > 0 && (
        <p className={styles.warning}>{describeMissingPages(failedPageNumbers)}</p>
      )}
      <ExportLinks jobId={jobId} />
    </section>
  )
}

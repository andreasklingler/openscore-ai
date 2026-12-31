import { ButtonLink } from '../../components/ButtonLink.tsx'
import { downloadPathOfJob } from '../../lib/downloadPath.ts'
import { describeMissingPages } from './missingPages.ts'
import styles from './ScoreDownload.module.css'

type ScoreDownloadProps = {
  jobId: string
  failedPageNumbers: readonly number[]
}

/** The way to everything that can be downloaded, with a word on pages the score still lacks. */
export function ScoreDownload({ jobId, failedPageNumbers }: ScoreDownloadProps) {
  return (
    <section className={styles.download} aria-label="Download">
      {failedPageNumbers.length > 0 && (
        <p className={styles.warning}>{describeMissingPages(failedPageNumbers)}</p>
      )}
      <ButtonLink variant="secondary" isMainAction href={downloadPathOfJob(jobId)}>
        Download
      </ButtonLink>
    </section>
  )
}

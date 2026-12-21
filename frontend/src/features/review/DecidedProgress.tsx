import { ProgressBar } from '../../components/ProgressBar.tsx'
import type { DecidedIssueCounts } from './decidedIssues.ts'
import { describeDecidedIssues } from './decidedIssues.ts'
import styles from './DecidedProgress.module.css'

type DecidedProgressProps = {
  counts: DecidedIssueCounts
}

/** How far the review is, for the top bar: "3 of 7 issues decided" and a bar beside it. */
export function DecidedProgress({ counts }: DecidedProgressProps) {
  return (
    <div className={styles.progress}>
      <span className={styles.text}>{describeDecidedIssues(counts)}</span>
      <div className={styles.bar}>
        <ProgressBar doneCount={counts.decidedCount} totalCount={counts.totalCount} />
      </div>
    </div>
  )
}

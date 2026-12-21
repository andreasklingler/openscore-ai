import { progressPercent } from './progressPercent.ts'
import styles from './ProgressBar.module.css'

type ProgressBarProps = {
  doneCount: number
  totalCount: number
}

/**
 * A thin bar showing `doneCount` of `totalCount`. It is decorative and hidden from screen readers:
 * a text next to it, such as "1 of 3 pages done", carries the meaning.
 */
export function ProgressBar({ doneCount, totalCount }: ProgressBarProps) {
  const filledPercent = progressPercent({ doneCount, totalCount })
  return (
    <div className={styles.track} aria-hidden="true">
      <div className={styles.fill} style={{ width: `${filledPercent}%` }} />
    </div>
  )
}

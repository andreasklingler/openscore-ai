import type { JobState } from '../../api/apiClient.ts'
import { JOB_STATE_LABELS } from '../../lib/jobLabels.ts'
import { JOB_STATUS_TONES } from './jobStatusTones.ts'
import styles from './StatusBadge.module.css'

type StatusBadgeProps = {
  jobState: JobState
}

/** A pill with a dot and the job state in words, coloured by its tone. */
export function StatusBadge({ jobState }: StatusBadgeProps) {
  return (
    <span className={styles.badge} data-tone={JOB_STATUS_TONES[jobState]}>
      <span className={styles.dot} aria-hidden="true" />
      {JOB_STATE_LABELS[jobState]}
    </span>
  )
}

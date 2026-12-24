import type { BackendStatus } from '../api/health.ts'
import styles from './BackendStatusIndicator.module.css'

type BackendStatusIndicatorProps = {
  backendStatus: BackendStatus
}

/** "Backend status: ok" with a coloured dot; the words carry the meaning, the dot only repeats it. */
export function BackendStatusIndicator({ backendStatus }: BackendStatusIndicatorProps) {
  return (
    <p className={styles.status}>
      <span className={styles.dot} data-status={backendStatus} aria-hidden="true" />
      <span>
        Backend status: <span className={styles.value}>{backendStatus}</span>
      </span>
    </p>
  )
}

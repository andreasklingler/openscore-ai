import type { ReactNode } from 'react'
import styles from './Notice.module.css'

/** The colours of a notice: bad for errors, warn for warnings, accent-soft for information. */
export type NoticeTone = 'error' | 'warning' | 'info'

/** The live region role of a notice; the caller chooses it, or none for a static message. */
export type NoticeRole = 'alert' | 'status'

type NoticeProps = {
  tone: NoticeTone
  role?: NoticeRole
  children: ReactNode
}

const TONE_CLASS_NAMES: Record<NoticeTone, string | undefined> = {
  error: styles.error,
  warning: styles.warning,
  info: styles.info,
}

/** A full-width message, such as an upload error or "Page 3 is being read again". */
export function Notice({ tone, role, children }: NoticeProps) {
  const className = [styles.notice, TONE_CLASS_NAMES[tone]].join(' ')
  return (
    <div className={className} role={role}>
      {children}
    </div>
  )
}

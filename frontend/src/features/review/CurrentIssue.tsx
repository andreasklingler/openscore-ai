import { type ReactNode, useId } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import styles from './CurrentIssue.module.css'
import { describeIssueLocation, describeSuggestedAction } from './issueDescriptions.ts'

type CurrentIssueProps = {
  issue: ReviewIssueResponse
  /** The buttons that decide the issue. */
  children: ReactNode
}

/** The selected issue: where it is, its message, its suggestion in words and its buttons. */
export function CurrentIssue({ issue, children }: CurrentIssueProps) {
  const headingId = useId()
  return (
    <section className={styles.currentIssue} aria-labelledby={headingId}>
      <h3 id={headingId}>{describeIssueLocation(issue)}</h3>
      <p className={styles.message}>{issue.message}</p>
      <p className={styles.suggestion}>{describeSuggestedAction(issue)}</p>
      {children}
    </section>
  )
}

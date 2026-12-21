import { useId } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import styles from './CurrentIssue.module.css'
import { describeIssueLocation, describeSuggestedAction } from './issueDescriptions.ts'

type CurrentIssueProps = {
  issue: ReviewIssueResponse
}

/** The selected issue: where it is, its message and its suggestion in words. */
export function CurrentIssue({ issue }: CurrentIssueProps) {
  const headingId = useId()
  return (
    <section className={styles.currentIssue} aria-labelledby={headingId}>
      <h3 id={headingId}>{describeIssueLocation(issue)}</h3>
      <p className={styles.message}>{issue.message}</p>
      <p className={styles.suggestion}>{describeSuggestedAction(issue)}</p>
    </section>
  )
}

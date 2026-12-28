/** Keep every issue about a note as read, one after another. */
import { decideIssue } from '../../api/review.ts'

export function confirmationOf({
  jobId,
  issueIds,
}: {
  jobId: string
  issueIds: readonly string[]
}): (scoreVersion: number) => Promise<void> {
  // A step that is sent again must not decide an issue twice.
  const remaining = [...issueIds]
  return async (scoreVersion) => {
    let issueId = remaining[0]
    while (issueId !== undefined) {
      await decideIssue({ jobId, issueId, kind: 'keep', scoreVersion })
      remaining.shift()
      issueId = remaining[0]
    }
  }
}

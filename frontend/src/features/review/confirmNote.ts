/** "It is right": keep every issue about the note as read and lock what the note says. */
import { correctNote, decideIssue, type NoteReading } from '../../api/review.ts'

export type Confirmation = {
  jobId: string
  elementId: string
  reading: NoteReading
  issueIds: readonly string[]
}

export function confirmationOf({
  jobId,
  elementId,
  reading,
  issueIds,
}: Confirmation): (scoreVersion: number) => Promise<void> {
  // A step that is sent again skips the issues the server has already answered for.
  let decidedCount = 0
  return async (scoreVersion) => {
    for (const issueId of issueIds.slice(decidedCount)) {
      await decideIssue({ jobId, issueId, kind: 'keep', scoreVersion })
      decidedCount += 1
    }
    // A correction that changes nothing: it locks the bar of this voice against the AI.
    // It comes last, because it can close an issue by itself.
    const unchanged = { expected: reading, replacement: reading }
    await correctNote({ jobId, elementId, scoreVersion, ...unchanged })
  }
}

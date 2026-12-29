import type { ScoreVersionOfJob } from '../../api/review.ts'
import { useChecks } from './useChecks.ts'

/** Says that proposals are gone because their bar changed before they were answered. */
export function DroppedProposalsNote({ jobId, scoreVersion }: ScoreVersionOfJob) {
  const droppedCount = useChecks({ jobId, scoreVersion }).data?.dropped_count ?? 0
  if (droppedCount === 0) {
    return null
  }
  const proposals = droppedCount === 1 ? '1 proposal was' : `${droppedCount} proposals were`
  return <p>{proposals} dropped because the bar changed before you answered.</p>
}

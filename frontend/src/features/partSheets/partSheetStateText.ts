import type { PartSheetResponse } from '../../api/apiClient.ts'
import { JOB_FAILURE_REASON_LABELS } from '../../lib/jobLabels.ts'

/** Whether the AI's check of the sheet against the score is still to be done. */
export function isBeingChecked(partSheet: PartSheetResponse): boolean {
  return partSheet.check_state === 'waiting' || partSheet.check_state === 'checking'
}

/** Where reading a part sheet stands, in words. */
export function partSheetStateText(partSheet: PartSheetResponse): string {
  switch (partSheet.state) {
    case 'uploaded':
      return 'Waiting to be read'
    case 'reading':
      return 'Being read'
    case 'read':
      if (partSheet.is_in_score) {
        return 'Part of the score'
      }
      return isBeingChecked(partSheet) ? 'Read, now being checked against the score' : 'Read'
    case 'failed':
      return partSheet.failure_reason === null
        ? 'Could not be read'
        : JOB_FAILURE_REASON_LABELS[partSheet.failure_reason]
  }
}

/** A read scan can go into the score unless it is there already or checks a part. */
export function canBeAddedToScore(partSheet: PartSheetResponse): boolean {
  const isFree = !partSheet.is_in_score && partSheet.matched_part_id === null
  return partSheet.state === 'read' && isFree
}

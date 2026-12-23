import type { PartSheetResponse } from '../../api/apiClient.ts'
import { JOB_FAILURE_REASON_LABELS } from '../jobs/jobLabels.ts'

/** Where reading a part sheet stands, in words. */
export function partSheetStateText(partSheet: PartSheetResponse): string {
  switch (partSheet.state) {
    case 'uploaded':
      return 'Waiting to be read'
    case 'reading':
      return 'Being read'
    case 'read':
      return 'Read'
    case 'failed':
      return partSheet.failure_reason === null
        ? 'Could not be read'
        : JOB_FAILURE_REASON_LABELS[partSheet.failure_reason]
  }
}

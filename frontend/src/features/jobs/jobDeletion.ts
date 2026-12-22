import type { JobResponse } from '../../api/apiClient.ts'

/** True unless the worker is busy with the job; the backend rejects deleting it then. */
export function isJobDeletable({ state }: JobResponse): boolean {
  switch (state) {
    case 'uploaded':
    case 'awaiting_choice':
    case 'ready_for_review':
    case 'reviewed':
    case 'failed':
      return true
    case 'preparing':
    case 'surveying':
    case 'transcribing':
    case 'retrying_page':
      return false
  }
}

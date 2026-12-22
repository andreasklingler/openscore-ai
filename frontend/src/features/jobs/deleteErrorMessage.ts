import { ApiRequestError } from '../../api/apiRequestError.ts'

const UNEXPECTED_FAILURE_MESSAGE = 'Deleting failed. Check that the backend is running.'

/** The message to show for a failed deletion: the backend's own message when it sent one. */
export function deleteErrorMessage(error: Error): string {
  if (error instanceof ApiRequestError) {
    return error.message
  }
  return UNEXPECTED_FAILURE_MESSAGE
}

import { ApiRequestError } from '../../api/apiRequestError.ts'

const UNEXPECTED_FAILURE_MESSAGE = 'That did not work. Check that the backend is running.'

/** The backend's own message when it sent one. */
export function partSheetErrorMessage(error: Error): string {
  if (error instanceof ApiRequestError) {
    return error.message
  }
  return UNEXPECTED_FAILURE_MESSAGE
}

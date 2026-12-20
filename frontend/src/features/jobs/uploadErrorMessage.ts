import { ApiRequestError } from '../../api/apiRequestError.ts'

const UNREACHABLE_BACKEND_MESSAGE = 'The upload failed. Check that the backend is running.'
const UNEXPECTED_FAILURE_MESSAGE = 'The upload failed unexpectedly.'

/** The message to show for a failed upload: the backend's own message when it sent one. */
export function uploadErrorMessage(error: Error): string {
  if (error instanceof ApiRequestError) {
    return error.message
  }
  // fetch rejects with a TypeError when the server cannot be reached.
  if (error instanceof TypeError) {
    return UNREACHABLE_BACKEND_MESSAGE
  }
  return UNEXPECTED_FAILURE_MESSAGE
}

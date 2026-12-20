import { ApiRequestError } from '../../api/apiRequestError.ts'

const UNREACHABLE_BACKEND_MESSAGE = 'The upload failed. Check that the backend is running.'

/** The message to show for a failed upload: the backend's own message when it sent one. */
export function uploadErrorMessage(error: Error): string {
  if (error instanceof ApiRequestError) {
    return error.message
  }
  return UNREACHABLE_BACKEND_MESSAGE
}

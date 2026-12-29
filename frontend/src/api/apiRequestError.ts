/** A request the backend answered with an error, carrying its code and message for the user. */
export class ApiRequestError extends Error {
  readonly code: string

  constructor({ code, message }: { code: string; message: string }) {
    super(message)
    this.name = 'ApiRequestError'
    this.code = code
  }
}

const UNKNOWN_ERROR_CODE = 'unknown_error'
const UNKNOWN_ERROR_MESSAGE = 'The server answered with an unexpected error.'

type ErrorBodyFields = { code: string; message: string }

/**
 * Read `{"error": {"code": "...", "message": "..."}}`, the shape of every backend error answer
 * (see backend/app/api/shared/error_responses.py). The OpenAPI schema does not describe it yet.
 */
function readErrorBodyFields(responseBody: unknown): ErrorBodyFields | undefined {
  if (typeof responseBody !== 'object' || responseBody === null || !('error' in responseBody)) {
    return undefined
  }
  const errorField = responseBody.error
  if (typeof errorField !== 'object' || errorField === null) {
    return undefined
  }
  if (!('code' in errorField) || !('message' in errorField)) {
    return undefined
  }
  const { code, message } = errorField
  if (typeof code !== 'string' || typeof message !== 'string') {
    return undefined
  }
  return { code, message }
}

/** Turn the body of an error answer into an `ApiRequestError`, also when its shape is unknown. */
export function apiRequestErrorFromResponseBody(responseBody: unknown): ApiRequestError {
  const errorBodyFields = readErrorBodyFields(responseBody)
  if (errorBodyFields === undefined) {
    return new ApiRequestError({ code: UNKNOWN_ERROR_CODE, message: UNKNOWN_ERROR_MESSAGE })
  }
  return new ApiRequestError(errorBodyFields)
}

const UNEXPECTED_FAILURE_MESSAGE = 'That did not work. Check that the backend is running.'

/** The backend's own message when it sent one. */
export function userErrorMessage(error: Error): string {
  if (error instanceof ApiRequestError) {
    return error.message
  }
  return UNEXPECTED_FAILURE_MESSAGE
}

import { ApiRequestError } from './apiRequestError.ts'

/** How often a failed request is sent again when the server could not be reached. */
export const MAXIMUM_QUERY_RETRY_COUNT = 3

/**
 * Whether TanStack Query sends a failed request again. An answer from the backend
 * (`ApiRequestError`, for example 404 or 409) stays the same on retry, so it is shown at once;
 * only network failures are retried.
 */
export function shouldRetryQuery(failureCount: number, error: Error): boolean {
  if (error instanceof ApiRequestError) {
    return false
  }
  return failureCount < MAXIMUM_QUERY_RETRY_COUNT
}

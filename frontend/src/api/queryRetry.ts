/** How often a request that failed on the network is sent again. */
export const MAXIMUM_QUERY_RETRY_COUNT = 3

/**
 * Whether TanStack Query sends a failed request again. Only network failures are retried: `fetch`
 * reports them as `TypeError`. Every other error, such as an answer of the backend
 * (`ApiRequestError`, for example 404 or 409) or a score Verovio cannot draw, fails the same way
 * on every try, so it is shown at once.
 */
export function shouldRetryQuery(failureCount: number, error: Error): boolean {
  const isNetworkFailure = error instanceof TypeError
  return isNetworkFailure && failureCount < MAXIMUM_QUERY_RETRY_COUNT
}

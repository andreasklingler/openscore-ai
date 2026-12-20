import { vi } from 'vitest'

export type FakeResponse = {
  status: number
  body: unknown
}

/**
 * Replace `fetch` with a fake that answers each call with the next response in `responses`
 * and repeats the last one after that. Returns the mock to inspect the requests.
 */
export function stubFetchWithResponses(responses: readonly FakeResponse[]) {
  let callIndex = 0
  const fakeFetch = vi.fn(async (_request: Request) => {
    const response = responses[Math.min(callIndex, responses.length - 1)]
    callIndex += 1
    if (response === undefined) {
      throw new Error('stubFetchWithResponses needs at least one response')
    }
    return Response.json(response.body, { status: response.status })
  })
  vi.stubGlobal('fetch', fakeFetch)
  return fakeFetch
}

/** Replace `fetch` with one that fails like an unreachable server. */
export function stubFetchWithNetworkFailure() {
  const fakeFetch = vi.fn(async (_request: Request): Promise<Response> => {
    throw new TypeError('Failed to fetch')
  })
  vi.stubGlobal('fetch', fakeFetch)
  return fakeFetch
}

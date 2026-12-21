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

export type FakeJsonRouteResponse = {
  status: number
  body: unknown
}

export type FakeTextRouteResponse = {
  status: number
  text: string
}

export type FakeRouteResponse = FakeJsonRouteResponse | FakeTextRouteResponse

function responseOfFakeRouteResponse(routeResponse: FakeRouteResponse): Response {
  if ('text' in routeResponse) {
    return new Response(routeResponse.text, { status: routeResponse.status })
  }
  return Response.json(routeResponse.body, { status: routeResponse.status })
}

/**
 * Replace `fetch` with a fake that answers each request by its path and query
 * (`/api/v1/jobs/1/score.musicxml?version=1`), for screens that send several requests at once.
 * The answers can be changed later through the returned `responsesByPath`.
 */
export function stubFetchByPath(initialResponsesByPath: Record<string, FakeRouteResponse>) {
  const responsesByPath = new Map(Object.entries(initialResponsesByPath))
  const fakeFetch = vi.fn(async (request: Request) => {
    const requestUrl = new URL(request.url)
    const pathWithQuery = `${requestUrl.pathname}${requestUrl.search}`
    const routeResponse = responsesByPath.get(pathWithQuery)
    if (routeResponse === undefined) {
      throw new Error(`stubFetchByPath has no response for ${pathWithQuery}`)
    }
    return responseOfFakeRouteResponse(routeResponse)
  })
  vi.stubGlobal('fetch', fakeFetch)
  return { fakeFetch, responsesByPath }
}

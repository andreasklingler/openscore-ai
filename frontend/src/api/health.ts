export type BackendStatus = 'checking' | 'ok' | 'unreachable'

const HEALTH_ENDPOINT = '/api/health'

function isHealthyResponseBody(responseBody: unknown): boolean {
  if (typeof responseBody !== 'object' || responseBody === null) {
    return false
  }
  return 'status' in responseBody && responseBody.status === 'ok'
}

export async function fetchBackendStatus(): Promise<BackendStatus> {
  try {
    const response = await fetch(HEALTH_ENDPOINT)
    if (!response.ok) {
      return 'unreachable'
    }
    const responseBody: unknown = await response.json()
    const isHealthy = isHealthyResponseBody(responseBody)
    return isHealthy ? 'ok' : 'unreachable'
  } catch {
    return 'unreachable'
  }
}

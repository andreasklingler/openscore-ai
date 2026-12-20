import { apiClient } from './apiClient.ts'

export type BackendStatus = 'checking' | 'ok' | 'unreachable'

/** Ask the backend whether it is up; any failure counts as unreachable. */
export async function fetchBackendStatus(): Promise<BackendStatus> {
  try {
    const { data } = await apiClient.GET('/api/health')
    return data?.status === 'ok' ? 'ok' : 'unreachable'
  } catch {
    return 'unreachable'
  }
}

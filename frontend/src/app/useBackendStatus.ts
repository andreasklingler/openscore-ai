import { useQuery } from '@tanstack/react-query'

import { type BackendStatus, fetchBackendStatus } from '../api/health.ts'

const BACKEND_STATUS_QUERY_KEY = ['backendStatus'] as const

/** Whether the backend is up, `checking` until the first answer. */
export function useBackendStatus(): BackendStatus {
  const backendStatusQuery = useQuery({
    queryKey: BACKEND_STATUS_QUERY_KEY,
    queryFn: fetchBackendStatus,
  })
  return backendStatusQuery.data ?? 'checking'
}

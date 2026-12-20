import { describe, expect, it } from 'vitest'

import { stubFetchWithNetworkFailure, stubFetchWithResponses } from '../testing/fakeFetch.ts'
import { fetchBackendStatus } from './health.ts'

describe('fetchBackendStatus', () => {
  it('reports ok when the backend answers with status ok', async () => {
    stubFetchWithResponses([{ status: 200, body: { status: 'ok' } }])

    await expect(fetchBackendStatus()).resolves.toBe('ok')
  })

  it('reports unreachable for an error status', async () => {
    stubFetchWithResponses([{ status: 503, body: {} }])

    await expect(fetchBackendStatus()).resolves.toBe('unreachable')
  })

  it('reports unreachable for an unexpected body', async () => {
    stubFetchWithResponses([{ status: 200, body: { status: 'starting' } }])

    await expect(fetchBackendStatus()).resolves.toBe('unreachable')
  })

  it('reports unreachable when the request fails', async () => {
    stubFetchWithNetworkFailure()

    await expect(fetchBackendStatus()).resolves.toBe('unreachable')
  })
})

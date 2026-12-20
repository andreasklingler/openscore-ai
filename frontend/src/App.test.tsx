import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { App } from './App.tsx'
import { stubFetchWithResponses } from './testing/fakeFetch.ts'
import { renderWithQueryClient } from './testing/renderWithQueryClient.tsx'

describe('App', () => {
  it('shows the backend status, the upload form and the uploads', async () => {
    stubFetchWithResponses([{ status: 200, body: { jobs: [], status: 'ok' } }])

    renderWithQueryClient(<App />)

    expect(screen.getByRole('heading', { name: 'Upload a sheet' })).toBeInTheDocument()
    expect(await screen.findByText('No uploads yet.')).toBeInTheDocument()
    expect(await screen.findByText('ok')).toBeInTheDocument()
  })
})

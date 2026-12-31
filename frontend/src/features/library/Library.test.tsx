import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { PieceResponse } from '../../api/apiClient.ts'
import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob } from '../../testing/sampleJobs.ts'
import { Library } from './Library.tsx'

const EVENING = sampleJob({ id: 'a', upload_file_name: 'one.pdf', state: 'ready_for_review' })
const REQUIEM = sampleJob({ id: 'b', upload_file_name: 'two.pdf', state: 'ready_for_review' })

function piece(overrides: Partial<PieceResponse>): PieceResponse {
  return {
    job_id: 'a',
    title: null,
    composer: null,
    first_words: null,
    voice_types: [],
    instruments: [],
    tags: [],
    ...overrides,
  }
}

function stubLibrary() {
  const pieces = [
    piece({ job_id: 'a', title: 'Abendlied', first_words: 'Still wird es' }),
    piece({ job_id: 'b', title: 'Introitus', instruments: ['organ'] }),
  ]
  return stubFetchByPath({
    '/api/v1/jobs': { status: 200, body: { jobs: [EVENING, REQUIEM] } },
    '/api/v1/library': { status: 200, body: { pieces } },
  })
}

describe('Library', () => {
  it('finds a piece by its first words', async () => {
    stubLibrary()
    renderWithQueryClient(<Library />)
    await screen.findByText('Abendlied')

    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'still' } })

    expect(screen.getByText('Abendlied')).toBeInTheDocument()
    expect(screen.queryByText('Introitus')).not.toBeInTheDocument()
  })

  it('filters by instrument', async () => {
    stubLibrary()
    renderWithQueryClient(<Library />)
    const filters = await screen.findByRole('group', { name: 'Filters' })

    fireEvent.click(within(filters).getByRole('button', { name: 'With organ' }))

    expect(screen.getByText('Introitus')).toBeInTheDocument()
    expect(screen.queryByText('Abendlied')).not.toBeInTheDocument()
  })

  it('saves the piece details with a new tag', async () => {
    const { fakeFetch, responsesByPath } = stubLibrary()
    responsesByPath.set('/api/v1/jobs/a/piece-labels', { status: 200, body: piece({}) })
    renderWithQueryClient(<Library />)

    fireEvent.click(await screen.findByRole('button', { name: 'Edit details of one.pdf' }))
    const tagField = screen.getByRole('textbox', { name: 'Tags, separated by commas' })
    fireEvent.change(tagField, { target: { value: 'Lent, ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(screen.queryByRole('form')).not.toBeInTheDocument())
    const requests = fakeFetch.mock.calls.map(([request]) => request)
    const saveRequest = requests.find((request) => request.method === 'PUT')
    expect(await saveRequest?.clone().json()).toMatchObject({ title: 'Abendlied', tags: ['Lent'] })
  })
})

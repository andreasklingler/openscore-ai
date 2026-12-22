import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { stubFetchWithNetworkFailure, stubFetchWithResponses } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob } from '../../testing/sampleJobs.ts'
import { DeleteJob } from './DeleteJob.tsx'
import { JobListItem } from './JobListItem.tsx'

const job = sampleJob({ upload_file_name: 'waltz.pdf', state: 'reviewed' })

async function openConfirmation() {
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Delete waltz.pdf' }))
  return user
}

describe('DeleteJob', () => {
  it('sends nothing until the user confirms', async () => {
    const fakeFetch = vi.fn(async (_request: Request) => new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fakeFetch)
    renderWithQueryClient(<DeleteJob job={job} />)

    const user = await openConfirmation()
    expect(fakeFetch).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Delete for good' }))

    const request = fakeFetch.mock.calls[0]?.[0]
    expect(request?.method).toBe('DELETE')
    expect(request?.url).toContain(`/api/v1/jobs/${job.id}`)
  })

  it('keeps the upload when the user cancels', async () => {
    const fakeFetch = stubFetchWithResponses([])
    renderWithQueryClient(<DeleteJob job={job} />)

    const user = await openConfirmation()
    await user.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(screen.getByRole('button', { name: 'Delete waltz.pdf' })).toBeInTheDocument()
    expect(fakeFetch).not.toHaveBeenCalled()
  })

  it('keeps the keyboard focus on the confirmation and back on the button', async () => {
    renderWithQueryClient(<DeleteJob job={job} />)

    const user = await openConfirmation()
    expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(screen.getByRole('button', { name: 'Delete waltz.pdf' })).toHaveFocus()
  })

  it('shows why the backend refused', async () => {
    const message = 'This is not possible while the job is retrying_page.'
    stubFetchWithResponses([
      { status: 409, body: { error: { code: 'job_state_conflict', message } } },
    ])
    renderWithQueryClient(<DeleteJob job={job} />)

    const user = await openConfirmation()
    await user.click(screen.getByRole('button', { name: 'Delete for good' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
  })

  it('says when the backend cannot be reached', async () => {
    stubFetchWithNetworkFailure()
    renderWithQueryClient(<DeleteJob job={job} />)

    const user = await openConfirmation()
    await user.click(screen.getByRole('button', { name: 'Delete for good' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Deleting failed.')
  })

  it.each(['preparing', 'surveying', 'transcribing', 'retrying_page'] as const)(
    'is not offered while the job is %s',
    (state) => {
      renderWithQueryClient(<JobListItem job={sampleJob({ state })} />)

      expect(screen.queryByRole('button', { name: /^Delete/ })).not.toBeInTheDocument()
    },
  )

  it.each(['uploaded', 'ready_for_review', 'reviewed', 'failed'] as const)(
    'is offered while the job is %s',
    (state) => {
      const failure_reason = state === 'failed' ? 'internal_error' : null
      renderWithQueryClient(<JobListItem job={sampleJob({ state, failure_reason })} />)

      expect(screen.getByRole('button', { name: /^Delete/ })).toBeInTheDocument()
    },
  )
})

import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { PartSheetResponse } from '../../api/apiClient.ts'
import { stubFetchWithResponses } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { PartSheets } from './PartSheets.tsx'

const JOB_ID = '7d1f3c52-2b8e-4a39-9f43-6c1e0b5f2a10'

function samplePartSheet(overrides: Partial<PartSheetResponse> = {}): PartSheetResponse {
  return {
    source_number: 2,
    upload_file_name: 'soprano.pdf',
    state: 'read',
    failure_reason: null,
    page_count: 1,
    matched_part_id: null,
    suggested_part_id: null,
    check_state: null,
    ...overrides,
  }
}

function listBody(partSheets: PartSheetResponse[]) {
  return { part_sheets: partSheets, score_parts: [{ part_id: 'P1', name: 'Soprano' }] }
}

async function openPanel() {
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Part sheets (optional)' }))
  return user
}

describe('PartSheets', () => {
  it('asks for nothing until it is opened', () => {
    const fakeFetch = stubFetchWithResponses([])

    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)

    expect(fakeFetch).not.toHaveBeenCalled()
  })

  it('lists each sheet with where reading it stands', async () => {
    const failed = samplePartSheet({
      source_number: 3,
      upload_file_name: 'alto.pdf',
      state: 'failed',
      failure_reason: 'no_music_found',
    })
    stubFetchWithResponses([{ status: 200, body: listBody([samplePartSheet(), failed]) }])
    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)

    await openPanel()

    expect(await screen.findByText('soprano.pdf')).toBeInTheDocument()
    expect(screen.getByText('No music was found in the PDF.')).toBeInTheDocument()
  })

  it('uploads the picked file to the job', async () => {
    const fakeFetch = stubFetchWithResponses([{ status: 200, body: listBody([]) }])
    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)
    const user = await openPanel()

    await user.upload(
      screen.getByLabelText('PDF of a part sheet'),
      new File(['%PDF-'], 'tenor.pdf', { type: 'application/pdf' }),
    )

    const sent = fakeFetch.mock.calls.map(([request]) => `${request.method} ${request.url}`)
    expect(sent).toContain(`POST ${window.location.origin}/api/v1/jobs/${JOB_ID}/part-sheets`)
  })

  it('removes a sheet by its number', async () => {
    const fakeFetch = stubFetchWithResponses([{ status: 200, body: listBody([samplePartSheet()]) }])
    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)
    const user = await openPanel()

    await user.click(await screen.findByRole('button', { name: 'Remove soprano.pdf' }))

    const sent = fakeFetch.mock.calls.map(([request]) => `${request.method} ${request.url}`)
    expect(sent).toContain(`DELETE ${window.location.origin}/api/v1/jobs/${JOB_ID}/part-sheets/2`)
  })

  it('shows why the backend refused', async () => {
    const message = 'A job can have at most 30 part sheets.'
    stubFetchWithResponses([{ status: 422, body: { error: { code: 'invalid_upload', message } } }])
    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)

    await openPanel()

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
  })

  it('keeps showing an upload as running while a sheet is removed', async () => {
    const neverAnswered = new Promise<Response>(() => {})
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) =>
        request.method === 'POST'
          ? neverAnswered
          : Response.json(listBody([samplePartSheet()]), { status: 200 }),
      ),
    )
    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)
    const user = await openPanel()
    await user.upload(
      screen.getByLabelText('PDF of a part sheet'),
      new File(['%PDF-'], 'tenor.pdf', { type: 'application/pdf' }),
    )

    await user.click(await screen.findByRole('button', { name: 'Remove soprano.pdf' }))

    expect(screen.getByRole('button', { name: 'Uploading…' })).toBeDisabled()
  })

  it('presets the suggested part and sends it when confirmed', async () => {
    const suggested = samplePartSheet({ suggested_part_id: 'P1' })
    const fakeFetch = stubFetchWithResponses([{ status: 200, body: listBody([suggested]) }])
    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)
    const user = await openPanel()
    expect(await screen.findByLabelText('Which part is soprano.pdf?')).toHaveValue('P1')

    await user.click(screen.getByRole('button', { name: 'Confirm the part of soprano.pdf' }))

    const sent = fakeFetch.mock.calls.map(([request]) => `${request.method} ${request.url}`)
    expect(sent).toContain(`PUT ${window.location.origin}/api/v1/jobs/${JOB_ID}/part-sheets/2/part`)
    const put = fakeFetch.mock.calls.find(([request]) => request.method === 'PUT')
    await expect(put?.[0].json()).resolves.toEqual({ part_id: 'P1' })
  })

  it('says a sheet is being checked against the score', async () => {
    const checking = samplePartSheet({ matched_part_id: 'P1', check_state: 'checking' })
    stubFetchWithResponses([{ status: 200, body: listBody([checking]) }])
    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)

    await openPanel()

    expect(await screen.findByText('Read, now being checked against the score')).toBeInTheDocument()
  })

  it('says a changed choice is not saved yet', async () => {
    const confirmed = samplePartSheet({ matched_part_id: 'P1' })
    stubFetchWithResponses([{ status: 200, body: listBody([confirmed]) }])
    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)
    const user = await openPanel()

    await user.selectOptions(await screen.findByLabelText('Which part is soprano.pdf?'), '')

    expect(screen.getByText('Not saved yet. Confirm to keep it.')).toBeInTheDocument()
  })

  it('has nothing to confirm once the shown part is confirmed', async () => {
    const confirmed = samplePartSheet({ matched_part_id: 'P1' })
    stubFetchWithResponses([{ status: 200, body: listBody([confirmed]) }])
    renderWithQueryClient(<PartSheets jobId={JOB_ID} />)

    await openPanel()

    expect(
      await screen.findByRole('button', { name: 'Confirm the part of soprano.pdf' }),
    ).toBeDisabled()
  })
})

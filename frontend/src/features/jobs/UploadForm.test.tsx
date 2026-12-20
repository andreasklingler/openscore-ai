import { screen, waitFor } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { stubFetchWithNetworkFailure, stubFetchWithResponses } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob } from '../../testing/sampleJobs.ts'
import { UploadForm } from './UploadForm.tsx'

const SAMPLE_PDF = new File(['%PDF-'], 'melody.pdf', { type: 'application/pdf' })

describe('UploadForm', () => {
  it('keeps the upload button disabled until a file is picked', () => {
    renderWithQueryClient(<UploadForm />)

    expect(screen.getByRole('button', { name: 'Upload' })).toBeDisabled()
  })

  it('uploads the picked PDF', async () => {
    const fakeFetch = stubFetchWithResponses([{ status: 201, body: sampleJob() }])
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm />)

    await user.upload(screen.getByLabelText('PDF of a music sheet'), SAMPLE_PDF)
    await user.click(screen.getByRole('button', { name: 'Upload' }))

    await waitFor(() => {
      const fileInput = screen.getByLabelText<HTMLInputElement>('PDF of a music sheet')
      expect(fileInput.files).toHaveLength(0)
    })
    expect(fakeFetch.mock.calls[0]?.[0].method).toBe('POST')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows the message of a rejected upload', async () => {
    const rejectionBody = {
      error: { code: 'invalid_upload', message: 'The PDF has too many pages.' },
    }
    stubFetchWithResponses([{ status: 400, body: rejectionBody }])
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm />)

    await user.upload(screen.getByLabelText('PDF of a music sheet'), SAMPLE_PDF)
    await user.click(screen.getByRole('button', { name: 'Upload' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('The PDF has too many pages.')
  })

  it('points to the backend when it cannot be reached', async () => {
    stubFetchWithNetworkFailure()
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm />)

    await user.upload(screen.getByLabelText('PDF of a music sheet'), SAMPLE_PDF)
    await user.click(screen.getByRole('button', { name: 'Upload' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Check that the backend is running.')
  })
})

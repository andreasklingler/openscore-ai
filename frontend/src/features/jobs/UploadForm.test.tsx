import { fireEvent, screen, waitFor } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { stubFetchWithResponses } from '../../testing/fakeFetch.ts'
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
})

describe('UploadForm with several PDFs', () => {
  it('uploads each as its own piece and keeps the rejected one picked', async () => {
    const rejectionBody = {
      error: { code: 'invalid_upload', message: 'The PDF has too many pages.' },
    }
    const fakeFetch = stubFetchWithResponses([
      { status: 400, body: rejectionBody },
      { status: 201, body: sampleJob() },
    ])
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm />)
    const secondPdf = new File(['%PDF-'], 'canon.pdf', { type: 'application/pdf' })

    await user.upload(screen.getByLabelText('PDF of a music sheet'), [SAMPLE_PDF, secondPdf])
    await user.click(screen.getByRole('button', { name: 'Upload' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'melody.pdf: The PDF has too many pages.',
    )
    expect(screen.getByText('melody.pdf')).toBeInTheDocument()
    expect(fakeFetch.mock.calls).toHaveLength(2)
  })
})

describe('UploadForm overnight', () => {
  it('asks for an overnight reading only where it is offered', async () => {
    const fakeFetch = stubFetchWithResponses([{ status: 201, body: sampleJob() }])
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm offersOvernightReading />)

    await user.upload(screen.getByLabelText('PDF of a music sheet'), SAMPLE_PDF)
    await user.click(screen.getByRole('checkbox', { name: /Read overnight/ }))
    await user.click(screen.getByRole('button', { name: 'Upload' }))

    await waitFor(() => expect(fakeFetch.mock.calls).toHaveLength(1))
    const sent = await fakeFetch.mock.calls[0]?.[0].formData()
    expect(sent?.get('read_overnight')).toBe('true')
  })
})

describe('UploadForm drop zone', () => {
  it('picks a dropped PDF and uploads it', async () => {
    const fakeFetch = stubFetchWithResponses([{ status: 201, body: sampleJob() }])
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm />)

    fireEvent.drop(screen.getByText('PDF of a music sheet'), {
      dataTransfer: { files: fileListOf(SAMPLE_PDF) },
    })
    expect(screen.getByText('melody.pdf')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Upload' }))

    await waitFor(() => {
      expect(screen.getByText('No file chosen')).toBeInTheDocument()
    })
    expect(fakeFetch.mock.calls[0]?.[0].method).toBe('POST')
  })
})

/** A minimal array-like `FileList` for drop events, which happy-dom does not let tests build. */
function fileListOf(...files: File[]): Pick<FileList, 'length' | 'item'> {
  return { ...files, length: files.length, item: (index: number) => files[index] ?? null }
}

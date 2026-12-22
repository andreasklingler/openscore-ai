import { fireEvent, screen, waitFor } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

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

  it.each([
    ['ticked by default', false, 'true'],
    ['unticked', true, 'false'],
  ])('asks to check the parts first when %s', async (_name, unticks, sent) => {
    const fakeFetch = stubFetchWithResponses([{ status: 201, body: sampleJob() }])
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm />)

    await user.upload(screen.getByLabelText('PDF of a music sheet'), SAMPLE_PDF)
    if (unticks) {
      await user.click(screen.getByLabelText('Check title and parts before reading'))
    }
    await user.click(screen.getByRole('button', { name: 'Upload' }))

    await waitFor(() => {
      expect(fakeFetch).toHaveBeenCalled()
    })
    const sentForm = await fakeFetch.mock.calls[0]?.[0].formData()
    expect(sentForm?.get('check_parts_first')).toBe(sent)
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

  it('keeps the picked file when nothing is dropped', async () => {
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm />)
    await user.upload(screen.getByLabelText('PDF of a music sheet'), SAMPLE_PDF)

    fireEvent.drop(screen.getByText('PDF of a music sheet'), {
      dataTransfer: { files: fileListOf() },
    })

    expect(screen.getByText('melody.pdf')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Upload' })).toBeEnabled()
  })

  it('highlights the drop zone while a file is dragged over it', () => {
    renderWithQueryClient(<UploadForm />)
    const dropZone = dropZoneOf(screen.getByText('PDF of a music sheet'))

    fireEvent.dragOver(dropZone)
    expect(dropZone).toHaveAttribute('data-file-dragged-over', 'true')

    fireEvent(dropZone, dragLeaveEventTowards(screen.getByText('No file chosen')))
    expect(dropZone).toHaveAttribute('data-file-dragged-over', 'true')

    fireEvent(dropZone, dragLeaveEventTowards(document.body))
    expect(dropZone).toHaveAttribute('data-file-dragged-over', 'false')
  })

  it('names the picked file on the choose button', () => {
    renderWithQueryClient(<UploadForm />)

    expect(screen.getByRole('button', { name: 'Choose a PDF' })).toHaveAccessibleDescription(
      'No file chosen',
    )
  })

  it('shows the picked file name', async () => {
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm />)

    await user.upload(screen.getByLabelText('PDF of a music sheet'), SAMPLE_PDF)

    expect(screen.getByText('melody.pdf')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Upload' })).toBeEnabled()
  })

  it('opens the file picker from the choose button', async () => {
    const openPicker = vi.spyOn(HTMLInputElement.prototype, 'click')
    const user = userEvent.setup()
    renderWithQueryClient(<UploadForm />)

    await user.click(screen.getByRole('button', { name: 'Choose a PDF' }))

    expect(openPicker).toHaveBeenCalled()
  })
})

/** The drop zone around the label: the element that handles the drag events. */
function dropZoneOf(labelElement: HTMLElement): HTMLElement {
  const dropZone = labelElement.parentElement
  if (dropZone === null) {
    throw new Error('The label has no drop zone around it')
  }
  return dropZone
}

/**
 * A `dragleave` event that names the element the pointer moved to. happy-dom builds drag events
 * as plain `Event`s without `relatedTarget`, so the test builds a `MouseEvent` itself.
 */
function dragLeaveEventTowards(relatedTarget: Element): MouseEvent {
  return new MouseEvent('dragleave', { bubbles: true, relatedTarget })
}

/** A minimal `FileList` for drop events, which happy-dom does not let tests build. */
function fileListOf(...files: File[]): Pick<FileList, 'length' | 'item'> {
  return { length: files.length, item: (index: number) => files[index] ?? null }
}

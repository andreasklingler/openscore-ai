import { describe, expect, it } from 'vitest'

import { sampleJob } from '../testing/sampleJobs.ts'
import { stubFetchWithResponses } from '../testing/fakeFetch.ts'
import { ApiRequestError } from './apiRequestError.ts'
import { fetchJobs, uploadPdf } from './jobs.ts'

const INVALID_UPLOAD_BODY = { error: { code: 'invalid_upload', message: 'The file is not a PDF.' } }

describe('fetchJobs', () => {
  it('throws the backend error when the list fails', async () => {
    stubFetchWithResponses([
      { status: 500, body: { error: { code: 'internal_error', message: 'Failed.' } } },
    ])

    await expect(fetchJobs()).rejects.toThrow(
      new ApiRequestError({ code: 'internal_error', message: 'Failed.' }),
    )
  })
})

describe('uploadPdf', () => {
  it('posts the file as multipart form data', async () => {
    const fakeFetch = stubFetchWithResponses([{ status: 201, body: sampleJob() }])

    await uploadPdf(new File(['%PDF-'], 'melody.pdf', { type: 'application/pdf' }))

    const request = fakeFetch.mock.calls[0]?.[0]
    const sentForm = await request?.formData()
    const sentFile = sentForm?.get('file')
    expect(request?.method).toBe('POST')
    expect(sentFile).toBeInstanceOf(File)
    expect(sentFile instanceof File ? sentFile.name : undefined).toBe('melody.pdf')
  })

  it('throws the backend error when the upload is rejected', async () => {
    stubFetchWithResponses([{ status: 400, body: INVALID_UPLOAD_BODY }])

    const upload = uploadPdf(new File(['not a pdf'], 'notes.txt'))

    await expect(upload).rejects.toThrow('The file is not a PDF.')
  })
})

import { describe, expect, it } from 'vitest'

import { sampleJob } from '../testing/sampleJobs.ts'
import { stubFetchByPath, stubFetchWithResponses } from '../testing/fakeFetch.ts'
import { ApiRequestError } from './apiRequestError.ts'
import { fetchJob, fetchJobs, uploadPdf } from './jobs.ts'

const INVALID_UPLOAD_BODY = { error: { code: 'invalid_upload', message: 'The file is not a PDF.' } }

describe('fetchJobs', () => {
  it('returns the jobs of the job list', async () => {
    const job = sampleJob()
    stubFetchWithResponses([{ status: 200, body: { jobs: [job] } }])

    const jobs = await fetchJobs()

    expect(jobs).toEqual([job])
  })

  it('requests the job list route', async () => {
    const fakeFetch = stubFetchWithResponses([{ status: 200, body: { jobs: [] } }])

    await fetchJobs()

    const request = fakeFetch.mock.calls[0]?.[0]
    expect(request?.method).toBe('GET')
    expect(request?.url).toBe(`${window.location.origin}/api/v1/jobs`)
  })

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
  it('returns the created job', async () => {
    const job = sampleJob({ state: 'uploaded', page_count: null, pages: [] })
    stubFetchWithResponses([{ status: 201, body: job }])

    const createdJob = await uploadPdf(
      new File(['%PDF-'], 'melody.pdf', { type: 'application/pdf' }),
    )

    expect(createdJob).toEqual(job)
  })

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

describe('fetchJob', () => {
  it('returns the requested job', async () => {
    const job = sampleJob()
    stubFetchByPath({ [`/api/v1/jobs/${job.id}`]: { status: 200, body: job } })

    const fetchedJob = await fetchJob(job.id)

    expect(fetchedJob).toEqual(job)
  })

  it('throws the backend error for an unknown job', async () => {
    const job = sampleJob()
    stubFetchByPath({
      [`/api/v1/jobs/${job.id}`]: {
        status: 404,
        body: { error: { code: 'not_found', message: 'No such job.' } },
      },
    })

    await expect(fetchJob(job.id)).rejects.toThrow(
      new ApiRequestError({ code: 'not_found', message: 'No such job.' }),
    )
  })
})

import { describe, expect, it } from 'vitest'

import { ApiRequestError, apiRequestErrorFromResponseBody } from './apiRequestError.ts'

describe('apiRequestErrorFromResponseBody', () => {
  it('keeps the code and message of a backend error body', () => {
    const responseBody = { error: { code: 'invalid_upload', message: 'The file is not a PDF.' } }

    const error = apiRequestErrorFromResponseBody(responseBody)

    expect(error).toBeInstanceOf(ApiRequestError)
    expect(error.code).toBe('invalid_upload')
    expect(error.message).toBe('The file is not a PDF.')
  })

  it('uses a generic error for a body that is not an object', () => {
    const error = apiRequestErrorFromResponseBody('Internal Server Error')

    expect(error.code).toBe('unknown_error')
  })

  it('uses a generic error for a body without an error object', () => {
    const error = apiRequestErrorFromResponseBody({ detail: [] })

    expect(error.code).toBe('unknown_error')
  })

  it('uses a generic error when the error object lacks a message', () => {
    const error = apiRequestErrorFromResponseBody({ error: { code: 'not_found' } })

    expect(error.code).toBe('unknown_error')
  })

  it('uses a generic error when the code is not a string', () => {
    const error = apiRequestErrorFromResponseBody({ error: { code: 404, message: 'Missing.' } })

    expect(error.code).toBe('unknown_error')
  })
})

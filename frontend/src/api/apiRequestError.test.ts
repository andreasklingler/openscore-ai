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
})

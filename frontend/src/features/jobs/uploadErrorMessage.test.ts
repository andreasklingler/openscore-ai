import { describe, expect, it } from 'vitest'

import { ApiRequestError } from '../../api/apiRequestError.ts'
import { uploadErrorMessage } from './uploadErrorMessage.ts'

describe('uploadErrorMessage', () => {
  it('shows the message the backend sent', () => {
    const error = new ApiRequestError({
      code: 'invalid_upload',
      message: 'The PDF has too many pages.',
    })

    expect(uploadErrorMessage(error)).toBe('The PDF has too many pages.')
  })

  it('points to the backend when the request itself failed', () => {
    const error = new TypeError('Failed to fetch')

    expect(uploadErrorMessage(error)).toBe('The upload failed. Check that the backend is running.')
  })

  it('reports any other error as unexpected', () => {
    const error = new SyntaxError('Unexpected end of JSON input')

    expect(uploadErrorMessage(error)).toBe('The upload failed unexpectedly.')
  })
})

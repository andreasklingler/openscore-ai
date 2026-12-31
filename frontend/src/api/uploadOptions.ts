/** What this installation offers when a piece is uploaded. */
import { apiClient } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'
import type { components } from './generatedSchema.ts'

export type UploadOptions = components['schemas']['UploadOptionsResponse']

export async function fetchUploadOptions(): Promise<UploadOptions> {
  const { data, error } = await apiClient.GET('/api/v1/upload-options')
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

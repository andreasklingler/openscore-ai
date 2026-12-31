import { apiClient, type PieceLabelsRequest, type PieceResponse } from './apiClient.ts'
import { apiRequestErrorFromResponseBody } from './apiRequestError.ts'

/** Every piece with its title, composer, first words, voices and tags. */
export async function fetchPieces(): Promise<PieceResponse[]> {
  const { data, error } = await apiClient.GET('/api/v1/library')
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data.pieces
}

export type PieceLabelsOfJob = {
  jobId: string
  labels: PieceLabelsRequest
}

/** Change a piece's title, composer, first words and tags. An empty text follows the sheet. */
export async function savePieceLabels({ jobId, labels }: PieceLabelsOfJob): Promise<PieceResponse> {
  const { data, error } = await apiClient.PUT('/api/v1/jobs/{job_id}/piece-labels', {
    params: { path: { job_id: jobId } },
    body: labels,
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

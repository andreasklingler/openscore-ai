import { keepPreviousData, useQuery } from '@tanstack/react-query'

import type { JobResponse, PieceResponse } from '../../api/apiClient.ts'
import { fetchPieces } from '../../api/library.ts'
import { LIBRARY_QUERY_KEY } from '../../lib/queryKeys.ts'

/** The pieces of the library, fetched again whenever a job was added, removed or changed. */
export function usePieces(jobs: JobResponse[]) {
  const jobRevisions = jobs.map((job) => `${job.id} ${job.last_changed_at}`)
  const piecesQuery = useQuery({
    queryKey: [...LIBRARY_QUERY_KEY, jobRevisions],
    queryFn: fetchPieces,
    enabled: jobs.length > 0,
    placeholderData: keepPreviousData,
  })
  const pieces = piecesQuery.data ?? []
  const pieceByJobId = new Map<string, PieceResponse>()
  for (const piece of pieces) {
    pieceByJobId.set(piece.job_id, piece)
  }
  return { pieceByJobId, hasLoadFailed: piecesQuery.isError }
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { PagePlacementRequest } from '../../api/apiClient.ts'
import {
  addScanToScore,
  fetchPlacementSuggestion,
  type ScanOfJob,
  takeScanOutOfScore,
} from '../../api/scanPlacement.ts'
import { jobQueryKey } from '../../lib/queryKeys.ts'

/** What the pages of a scan probably are, against the score as it is now. */
export function usePlacementSuggestion(scan: ScanOfJob) {
  return useQuery({
    queryKey: ['scanPlacement', scan.jobId, scan.sourceNumber],
    queryFn: () => fetchPlacementSuggestion(scan),
    // The score may have changed since it was last asked for.
    gcTime: 0,
  })
}

/** Add a scan to the score or take it out; the score and the list are fetched again after. */
export function useScanChanges(scan: ScanOfJob) {
  const queryClient = useQueryClient()
  const refetchScoreAndList = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: jobQueryKey(scan.jobId) }),
      queryClient.invalidateQueries({ queryKey: ['partSheets', scan.jobId] }),
      queryClient.invalidateQueries({ queryKey: ['scanPlacement', scan.jobId] }),
    ])
  const add = useMutation({
    mutationFn: (request: { scoreVersion: number; pages: PagePlacementRequest[] }) =>
      addScanToScore({ scan, ...request }),
    onSettled: refetchScoreAndList,
  })
  const takeOut = useMutation({
    mutationFn: async () => {
      const suggestion = await fetchPlacementSuggestion(scan)
      await takeScanOutOfScore({ scan, scoreVersion: suggestion.score_version })
    },
    onSettled: refetchScoreAndList,
  })
  return { add, takeOut }
}

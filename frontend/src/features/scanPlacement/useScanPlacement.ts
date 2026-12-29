import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  addScanToScore,
  fetchPlacementSuggestion,
  type ScanAddition,
  type ScanOfJob,
  takeScanOutOfScore,
} from '../../api/partSheets.ts'
import { jobQueryKey, partSheetsQueryKey, scanPlacementsQueryKey } from '../../lib/queryKeys.ts'

/** What the pages of a scan probably are, against the score as it is now. */
export function usePlacementSuggestion(scan: ScanOfJob) {
  return useQuery({
    queryKey: [...scanPlacementsQueryKey(scan.jobId), scan.sourceNumber],
    queryFn: () => fetchPlacementSuggestion(scan),
    // A suggestion from before the form was closed is never shown again.
    gcTime: 0,
  })
}

/** Fetch the score, the scan list and the suggestions again after a change. */
function useRefetchAfterScanChange(jobId: string) {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: jobQueryKey(jobId) }),
      queryClient.invalidateQueries({ queryKey: partSheetsQueryKey(jobId) }),
      queryClient.invalidateQueries({ queryKey: scanPlacementsQueryKey(jobId) }),
    ])
}

export function useAddScan(scan: ScanOfJob) {
  return useMutation({
    mutationFn: (addition: ScanAddition) => addScanToScore({ scan, addition }),
    onSettled: useRefetchAfterScanChange(scan.jobId),
  })
}

export function useTakeScanOut(scan: ScanOfJob) {
  return useMutation({
    mutationFn: async () => {
      // Removal keeps the bars changed since the scan was added, so the newest version will do.
      const suggestion = await fetchPlacementSuggestion(scan)
      await takeScanOutOfScore({ scan, scoreVersion: suggestion.score_version })
    },
    onSettled: useRefetchAfterScanChange(scan.jobId),
  })
}

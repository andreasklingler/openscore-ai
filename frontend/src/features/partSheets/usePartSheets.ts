import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { PartSheetResponse } from '../../api/apiClient.ts'
import { deletePartSheet, fetchPartSheets, uploadPartSheet } from '../../api/partSheets.ts'

/** How often the list is fetched again while a sheet still waits or is being read. */
export const PART_SHEET_POLL_INTERVAL_MILLISECONDS = 2000

function partSheetsQueryKey(jobId: string) {
  return ['partSheets', jobId] as const
}

export function isStillBeingRead(partSheet: PartSheetResponse): boolean {
  return partSheet.state === 'uploaded' || partSheet.state === 'reading'
}

/** A job's part sheets, fetched again while the worker still has one to read. */
export function usePartSheets(jobId: string) {
  return useQuery({
    queryKey: partSheetsQueryKey(jobId),
    queryFn: () => fetchPartSheets(jobId),
    refetchInterval: (query) => {
      const partSheets = query.state.data ?? []
      return partSheets.some(isStillBeingRead) ? PART_SHEET_POLL_INTERVAL_MILLISECONDS : false
    },
  })
}

/** Upload and remove part sheets; the list is fetched again after either. */
export function usePartSheetChanges(jobId: string) {
  const queryClient = useQueryClient()
  const refetchList = () => queryClient.invalidateQueries({ queryKey: partSheetsQueryKey(jobId) })
  const upload = useMutation({
    mutationFn: (pdfFile: File) => uploadPartSheet({ jobId, pdfFile }),
    onSettled: refetchList,
  })
  const remove = useMutation({
    mutationFn: (sourceNumber: number) => deletePartSheet({ jobId, sourceNumber }),
    onSettled: refetchList,
  })
  return { upload, remove }
}

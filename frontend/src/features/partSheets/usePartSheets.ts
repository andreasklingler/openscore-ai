import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { PartSheetResponse } from '../../api/apiClient.ts'
import {
  choosePartOfSheet,
  deletePartSheet,
  fetchPartSheets,
  uploadPartSheet,
} from '../../api/partSheets.ts'
import { jobQueryKey } from '../review/reviewQueryKeys.ts'

/** How often the list is fetched again while a sheet still waits or is being read. */
export const PART_SHEET_POLL_INTERVAL_MILLISECONDS = 2000

export type PartChoice = {
  sourceNumber: number
  partId: string | null
}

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
      const partSheets = query.state.data?.part_sheets ?? []
      return partSheets.some(isStillBeingRead) ? PART_SHEET_POLL_INTERVAL_MILLISECONDS : false
    },
  })
}

/** Upload, remove and match part sheets; the list is fetched again after each. */
export function usePartSheetChanges(jobId: string) {
  const queryClient = useQueryClient()
  const refetchList = () => queryClient.invalidateQueries({ queryKey: partSheetsQueryKey(jobId) })
  // Words a matched sheet has can fill the score, so the review and its drawing are stale too.
  const refetchListAndReview = () =>
    Promise.all([refetchList(), queryClient.invalidateQueries({ queryKey: jobQueryKey(jobId) })])
  const upload = useMutation({
    mutationFn: (pdfFile: File) => uploadPartSheet({ jobId, pdfFile }),
    onSettled: refetchList,
  })
  const remove = useMutation({
    mutationFn: (sourceNumber: number) => deletePartSheet({ jobId, sourceNumber }),
    onSettled: refetchListAndReview,
  })
  const choosePart = useMutation({
    mutationFn: ({ sourceNumber, partId }: PartChoice) =>
      choosePartOfSheet({ jobId, sourceNumber, partId }),
    onSettled: refetchListAndReview,
  })
  return { upload, remove, choosePart }
}

import type { PartSheetResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { CheckButton } from '../checks/CheckButton.tsx'
import type { CheckBasis } from '../checks/checksApi.ts'
import { TellForm } from '../checks/TellForm.tsx'
import { reviewedScoreOf } from '../checks/reviewedScore.ts'
import { usePartSheets } from '../partSheets/usePartSheets.ts'
import { barIndicesOf, type BarSelection } from '../review/barSelection.ts'

type SelectionChecksProps = {
  jobId: string
  reviewState: ReviewStateResponse
  bars: BarSelection
  partIds: readonly string[]
}

function isReadSheetOfSelectedPart({
  partSheet,
  partIds,
}: {
  partSheet: PartSheetResponse
  partIds: readonly string[]
}): boolean {
  const partId = partSheet.matched_part_id
  const isMatchedAndRead = partSheet.state === 'read' && partId !== null
  return isMatchedAndRead && (partIds.length === 0 || partIds.includes(partId))
}

/** One comparison per read sheet of a selected part; no selected parts means all parts. */
function useComparisons({ jobId, partIds }: { jobId: string; partIds: readonly string[] }) {
  const partSheets = usePartSheets(jobId).data?.part_sheets ?? []
  const comparisons: CheckBasis[] = []
  for (const partSheet of partSheets) {
    if (isReadSheetOfSelectedPart({ partSheet, partIds })) {
      const { source_number: sourceNumber, upload_file_name: name } = partSheet
      comparisons.push({ kind: 'sheet', sourceNumber, name })
    }
  }
  return comparisons
}

/** Tells the buttons of one selection apart. */
function buttonKey(basis: CheckBasis) {
  return basis.kind === 'sheet' ? basis.sourceNumber : basis.kind
}

/** What the AI can do with the selected bars: check, compare, or take a fact into account. */
export function SelectionChecks({ jobId, reviewState, bars, partIds }: SelectionChecksProps) {
  const comparisons = useComparisons({ jobId, partIds })
  const barIndices = barIndicesOf(bars)
  const selection = { jobId, review: reviewedScoreOf(reviewState), barIndices, partIds }
  const bases: CheckBasis[] = [{ kind: 'doubts' }, ...comparisons]
  // A new selection starts afresh, without the last error or the last words.
  const selectionKey = `${barIndices}-${partIds}`
  return (
    <>
      {bases.map((basis) => (
        <CheckButton key={`${buttonKey(basis)}-${selectionKey}`} {...selection} basis={basis} />
      ))}
      <TellForm key={selectionKey} {...selection} />
    </>
  )
}

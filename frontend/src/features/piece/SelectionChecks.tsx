import type { ReviewStateResponse } from '../../api/apiClient.ts'
import { CheckButton, type ComparedSheet } from '../checks/CheckButton.tsx'
import { reviewedScoreOf } from '../checks/reviewedScore.ts'
import { usePartSheets } from '../partSheets/usePartSheets.ts'
import { barIndicesOf, type BarSelection } from '../review/barSelection.ts'

type SelectionChecksProps = {
  jobId: string
  reviewState: ReviewStateResponse
  bars: BarSelection
  partIds: readonly string[]
}

/** The read sheets matched to a selected part; no selected parts means all of them. */
function useComparableSheets({ jobId, partIds }: { jobId: string; partIds: readonly string[] }) {
  const partSheets = usePartSheets(jobId).data?.part_sheets ?? []
  const comparableSheets: ComparedSheet[] = []
  for (const partSheet of partSheets) {
    const partId = partSheet.matched_part_id
    if (partSheet.state !== 'read' || partId === null) {
      continue
    }
    if (partIds.length === 0 || partIds.includes(partId)) {
      const { source_number: sourceNumber, upload_file_name: name } = partSheet
      comparableSheets.push({ sourceNumber, name, partId })
    }
  }
  return comparableSheets
}

/** What the AI can do with the selected bars: check them, or compare them with a part sheet. */
export function SelectionChecks({ jobId, reviewState, bars, partIds }: SelectionChecksProps) {
  const comparableSheets = useComparableSheets({ jobId, partIds })
  const barIndices = barIndicesOf(bars)
  const review = reviewedScoreOf(reviewState)
  return [null, ...comparableSheets].map((sheet) => (
    <CheckButton
      // A new selection starts afresh, without the last error.
      key={`${sheet?.sourceNumber}-${barIndices}-${partIds}`}
      jobId={jobId}
      review={review}
      barIndices={barIndices}
      partIds={partIds}
      sheet={sheet}
    />
  ))
}

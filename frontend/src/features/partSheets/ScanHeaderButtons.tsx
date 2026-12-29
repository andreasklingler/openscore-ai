import type { PartSheetResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import { usePartSheets } from './usePartSheets.ts'

type ScanHeaderButtonsProps = {
  jobId: string
  onShowScans: () => void
}

/** A read scan waits for the user until it is in the score or checks a part. */
function isWaitingToBePlaced(partSheet: PartSheetResponse): boolean {
  return partSheet.state === 'read' && !partSheet.is_in_score && partSheet.matched_part_id === null
}

/** "Add scan", and how many read scans still wait to be placed; both open the scans. */
export function ScanHeaderButtons({ jobId, onShowScans }: ScanHeaderButtonsProps) {
  const partSheets = usePartSheets(jobId).data?.part_sheets ?? []
  const waitingCount = partSheets.filter(isWaitingToBePlaced).length
  return (
    <>
      {waitingCount > 0 && (
        <Button variant="primary" onClick={onShowScans}>
          {waitingCount === 1 ? '1 scan to place' : `${waitingCount} scans to place`}
        </Button>
      )}
      <Button variant="secondary" onClick={onShowScans}>
        Add scan
      </Button>
    </>
  )
}

import { Button } from '../../components/Button.tsx'
import { canBeAddedToScore } from './partSheetStateText.ts'
import { usePartSheets } from './usePartSheets.ts'

type ScanHeaderButtonsProps = {
  jobId: string
  onShowScans: () => void
}

/** "Add scan", and how many read scans still wait to be placed; both open the scans. */
export function ScanHeaderButtons({ jobId, onShowScans }: ScanHeaderButtonsProps) {
  const partSheets = usePartSheets(jobId).data?.part_sheets ?? []
  const waitingCount = partSheets.filter(canBeAddedToScore).length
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

import { ScanHeaderButtons } from '../partSheets/ScanHeaderButtons.tsx'
import { ScoreDownload } from '../review/ScoreDownload.tsx'
import styles from './ReviewWorkspace.module.css'

type ScoreHeaderProps = {
  jobId: string
  /** How many notes are coloured as doubtful. */
  colouredNoteCount: number
  /** The download is offered only while the score can be exported. */
  canDownload: boolean
  failedPageNumbers: readonly number[]
  /** Takes the legend, the save state, Undo and Redo, which the drawn score fills in. */
  onSlotChange: (slot: HTMLElement | null) => void
  onShowScans: () => void
}

function describeColouredNotes(count: number): string {
  return count === 1 ? '1 coloured note' : `${count} coloured notes`
}

/** The line above the score: how much is left, saving, undoing, adding scans and downloading. */
export function ScoreHeader({
  jobId,
  colouredNoteCount,
  canDownload,
  failedPageNumbers,
  onSlotChange,
  onShowScans,
}: ScoreHeaderProps) {
  return (
    <div className={styles.scoreHeader}>
      <strong>{describeColouredNotes(colouredNoteCount)}</strong>
      <div ref={onSlotChange} className={styles.headerSlot} />
      <ScanHeaderButtons jobId={jobId} onShowScans={onShowScans} />
      {canDownload && <ScoreDownload jobId={jobId} failedPageNumbers={failedPageNumbers} />}
    </div>
  )
}

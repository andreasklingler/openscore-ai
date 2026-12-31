import { type ReactNode, useContext } from 'react'

import type { NotePlace } from '../../api/review.ts'
import { Button } from '../../components/Button.tsx'
import { ListeningContext } from '../../listening/listeningContext.ts'
import { boxPosition, BOX_WIDTH_IN_PIXELS } from './boxPosition.ts'
import styles from './NoteBox.module.css'
import type { PointedNote } from './pointedNote.ts'
import { FailedCutOut, ScanCutOut } from './ScanCutOut.tsx'

export type NotePlaceState =
  | { kind: 'loading' }
  | { kind: 'failed'; onRetry: () => void }
  /** No place for a note that was not read from the score pages, e.g. one a part sheet added. */
  | { kind: 'loaded'; place: NotePlace | undefined }

function CutOutOfState({ jobId, placeState }: { jobId: string; placeState: NotePlaceState }) {
  if (placeState.kind === 'loading') {
    return <p className={styles.placeholder}>Loading the scan…</p>
  }
  if (placeState.kind === 'failed') {
    return <FailedCutOut onRetry={placeState.onRetry} />
  }
  if (placeState.place === undefined) {
    return <p className={styles.placeholder}>This note was not read from the score pages.</p>
  }
  // A new page starts afresh, so one that failed does not hide the next.
  const { place } = placeState
  return (
    <ScanCutOut
      key={place.page_number}
      jobId={jobId}
      place={place}
      markedBox={place.note_box}
      description={`The note on page ${place.page_number} of the uploaded sheet`}
    />
  )
}

function PlayBarButton({ elementId }: { elementId: string }) {
  const { canPlayBarOf, playBarOf } = useContext(ListeningContext)
  if (!canPlayBarOf(elementId)) {
    return null
  }
  return (
    <Button variant="secondary" onClick={() => playBarOf(elementId)}>
      Play this bar
    </Button>
  )
}

type NoteBoxProps = {
  jobId: string
  note: PointedNote
  isPinned: boolean
  placeState: NotePlaceState
  reasons: readonly string[]
  /** What the note says and how to change it. */
  children: ReactNode
}

/** The scan of the pointed note's bar, and why the note is coloured. */
export function NoteBox({ jobId, note, isPinned, placeState, reasons, children }: NoteBoxProps) {
  return (
    <div
      className={styles.box}
      style={{ ...boxPosition({ note, isPinned }), width: BOX_WIDTH_IN_PIXELS }}
      role="dialog"
      aria-label="Note on scan"
      data-note-box
    >
      <CutOutOfState jobId={jobId} placeState={placeState} />
      {isPinned && <PlayBarButton elementId={note.elementId} />}
      {children}
      {reasons.map((reason) => (
        <p key={reason} className={styles.reason}>
          {reason}
        </p>
      ))}
    </div>
  )
}

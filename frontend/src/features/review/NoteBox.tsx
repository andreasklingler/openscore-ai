import { type CSSProperties, useState } from 'react'

import { type NotePlace, pageImageUrl } from '../../api/review.ts'
import styles from './NoteBox.module.css'
import type { PointedNote } from './pointedNote.ts'

const PERCENT = 100
const BOX_WIDTH_IN_PIXELS = 320
const GAP_IN_PIXELS = 12
/** Notes reach above and below their staff, so more than the bar itself is shown. */
const MARGIN_ABOVE_AND_BELOW = 0.3
const MARGIN_AT_THE_SIDES = 0.05

type Box = NotePlace['bar_box']

function widened(box: Box): Box {
  const sideMargin = (box.x1 - box.x0) * MARGIN_AT_THE_SIDES
  const heightMargin = (box.y1 - box.y0) * MARGIN_ABOVE_AND_BELOW
  return {
    x0: Math.max(box.x0 - sideMargin, 0),
    y0: Math.max(box.y0 - heightMargin, 0),
    x1: Math.min(box.x1 + sideMargin, 1),
    y1: Math.min(box.y1 + heightMargin, 1),
  }
}

/** Right of the note's bar, or left of it where the window ends, so the bar stays visible. */
function besideTheBar(note: PointedNote): CSSProperties {
  const rightOfBar = note.barRect.right + GAP_IN_PIXELS
  const fitsRight = rightOfBar + BOX_WIDTH_IN_PIXELS <= window.innerWidth
  const leftOfBar = note.barRect.left - BOX_WIDTH_IN_PIXELS - GAP_IN_PIXELS
  return {
    left: fitsRight ? rightOfBar : Math.max(leftOfBar, 0),
    top: Math.max(note.noteRect.top - GAP_IN_PIXELS * 4, GAP_IN_PIXELS),
    width: BOX_WIDTH_IN_PIXELS,
  }
}

/** The part of the page image around the bar, with the note marked. */
function ScanCutOut({ jobId, place }: { jobId: string; place: NotePlace }) {
  const [pageAspectRatio, setPageAspectRatio] = useState<number | null>(null)
  const shown = widened(place.bar_box)
  const shownWidth = shown.x1 - shown.x0
  const shownHeight = shown.y1 - shown.y0
  const note = place.note_box
  return (
    <div
      className={styles.cutOut}
      style={{ aspectRatio: ((pageAspectRatio ?? 1) * shownWidth) / shownHeight }}
    >
      <img
        className={styles.page}
        src={pageImageUrl({ jobId, pageNumber: place.page_number })}
        alt={`The note on page ${place.page_number} of the uploaded sheet`}
        style={{
          width: `${PERCENT / shownWidth}%`,
          transform: `translate(${-shown.x0 * PERCENT}%, ${-shown.y0 * PERCENT}%)`,
        }}
        onLoad={(event) =>
          setPageAspectRatio(event.currentTarget.naturalWidth / event.currentTarget.naturalHeight)
        }
      />
      <div
        className={styles.noteMark}
        style={{
          left: `${((note.x0 - shown.x0) / shownWidth) * PERCENT}%`,
          top: `${((note.y0 - shown.y0) / shownHeight) * PERCENT}%`,
          width: `${((note.x1 - note.x0) / shownWidth) * PERCENT}%`,
          height: `${((note.y1 - note.y0) / shownHeight) * PERCENT}%`,
        }}
      />
    </div>
  )
}

type NoteBoxProps = {
  jobId: string
  note: PointedNote
  /** Null for a note that was not read from the score pages, such as one a part sheet added. */
  place: NotePlace | null
  reasons: readonly string[]
}

/** The scan of the pointed note's bar, and why the note is coloured. */
export function NoteBox({ jobId, note, place, reasons }: NoteBoxProps) {
  return (
    <div className={styles.box} style={besideTheBar(note)} role="dialog" aria-label="Note on scan">
      {place === null ? (
        <p>This note was not read from the score pages.</p>
      ) : (
        <ScanCutOut jobId={jobId} place={place} />
      )}
      {reasons.map((reason) => (
        <p key={reason} className={styles.reason}>
          {reason}
        </p>
      ))}
    </div>
  )
}

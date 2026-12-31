import { useState } from 'react'

import { type NotePlace, pageImageUrl } from '../../api/review.ts'
import { CUT_OUT_WIDTH_IN_PIXELS } from './boxPosition.ts'
import styles from './NoteBox.module.css'

const PERCENT = 100
/** Notes reach above and below their staff, so more than the bar itself is shown. */
const MARGIN_ABOVE_AND_BELOW = 0.3
const MARGIN_AT_THE_SIDES = 0.05
/** A tall, narrow bar is shown narrower, so the box stays inside the window. */
const MAX_CUT_OUT_HEIGHT_IN_PIXELS = 240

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

type ScanCutOutProps = {
  jobId: string
  place: NotePlace
  /** The note to frame on the page, or `null` to show the bar alone. */
  markedBox: Box | null
  /** What the picture shows, for those who cannot see it. */
  description: string
}

/** The part of the page image around the bar. */
export function ScanCutOut({ jobId, place, markedBox, description }: ScanCutOutProps) {
  const [pageAspectRatio, setPageAspectRatio] = useState<number | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [hasFailed, setHasFailed] = useState(false)
  const cropBox = widened(place.bar_box)
  const cropWidth = cropBox.x1 - cropBox.x0
  const cropHeight = cropBox.y1 - cropBox.y0
  const cutOutAspectRatio = ((pageAspectRatio ?? 1) * cropWidth) / cropHeight

  function loadAgain(): void {
    setHasFailed(false)
    setAttempt((previous) => previous + 1)
  }

  if (hasFailed) {
    return <FailedCutOut onRetry={loadAgain} />
  }
  return (
    <div
      className={styles.cutOut}
      style={{
        aspectRatio: cutOutAspectRatio,
        width: Math.min(CUT_OUT_WIDTH_IN_PIXELS, MAX_CUT_OUT_HEIGHT_IN_PIXELS * cutOutAspectRatio),
      }}
    >
      <img
        key={attempt}
        className={styles.page}
        src={pageImageUrl({ jobId, pageNumber: place.page_number })}
        alt={description}
        style={{
          width: `${PERCENT / cropWidth}%`,
          transform: `translate(${-cropBox.x0 * PERCENT}%, ${-cropBox.y0 * PERCENT}%)`,
        }}
        onLoad={(event) =>
          setPageAspectRatio(event.currentTarget.naturalWidth / event.currentTarget.naturalHeight)
        }
        onError={() => setHasFailed(true)}
      />
      {markedBox !== null && (
        <div
          className={styles.noteMark}
          style={{
            left: `${((markedBox.x0 - cropBox.x0) / cropWidth) * PERCENT}%`,
            top: `${((markedBox.y0 - cropBox.y0) / cropHeight) * PERCENT}%`,
            width: `${((markedBox.x1 - markedBox.x0) / cropWidth) * PERCENT}%`,
            height: `${((markedBox.y1 - markedBox.y0) / cropHeight) * PERCENT}%`,
          }}
        />
      )}
    </div>
  )
}

/** A grey box in place of a scan that could not be loaded. */
export function FailedCutOut({ onRetry }: { onRetry: () => void }) {
  return (
    <div className={styles.placeholder}>
      <p>The scan could not be loaded.</p>
      <button type="button" onClick={onRetry}>
        Retry
      </button>
    </div>
  )
}

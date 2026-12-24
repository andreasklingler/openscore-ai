import { useState } from 'react'

import type { DoubtfulElements } from './doubtMarks.ts'
import { RenderedScoreView } from './RenderedScoreView.tsx'
import styles from './RenderedScoreView.module.css'
import { useRenderedScore } from './useReviewData.ts'

type RenderedScorePaneProps = {
  jobId: string
  scoreVersion: number
  aiRevision: string
  highlightedElementIds: readonly string[]
  doubtfulElements: DoubtfulElements
  correctedElementIds: readonly string[]
}

const NO_ELEMENT_IDS: readonly string[] = []

/** The drawn score of one version, or what keeps it from being shown. */
export function RenderedScorePane({
  jobId,
  scoreVersion,
  aiRevision,
  highlightedElementIds,
  doubtfulElements,
  correctedElementIds,
}: RenderedScorePaneProps) {
  const [showsAutomaticChanges, setShowsAutomaticChanges] = useState(false)
  const renderedScoreQuery = useRenderedScore({ jobId, scoreVersion, aiRevision })
  if (renderedScoreQuery.isError) {
    return <p role="alert">The score could not be drawn.</p>
  }
  if (renderedScoreQuery.data === undefined) {
    return <p>Drawing the score…</p>
  }
  const hasDoubts = doubtfulElements.noteIds.length > 0 || doubtfulElements.barIds.length > 0
  return (
    <>
      <RenderedScoreView
        svgPages={renderedScoreQuery.data}
        highlightedElementIds={highlightedElementIds}
        doubtfulElements={doubtfulElements}
        correctedElementIds={showsAutomaticChanges ? correctedElementIds : NO_ELEMENT_IDS}
      />
      <div className={styles.legend}>
        {hasDoubts && <span className={styles.doubtLegend}>Magenta notes and bars: doubtful.</span>}
        {correctedElementIds.length > 0 && (
          <label>
            <input
              type="checkbox"
              checked={showsAutomaticChanges}
              onChange={(event) => setShowsAutomaticChanges(event.target.checked)}
            />{' '}
            Show automatic changes
          </label>
        )}
        {showsAutomaticChanges && correctedElementIds.length > 0 && (
          <span className={styles.correctedLegend}>
            Orange notes were corrected automatically. Keep confirms a correction.
          </span>
        )}
      </div>
    </>
  )
}

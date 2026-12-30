import { useState } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import type { BarSelection } from './barSelection.ts'
import type { DoubtfulElements } from './doubtMarks.ts'
import { PointableScore } from './PointableScore.tsx'
import { RenderedScoreView } from './RenderedScoreView.tsx'
import { SelectableBars } from './SelectableBars.tsx'
import styles from './RenderedScoreView.module.css'
import { useRenderedScore, useSheetMistakes } from './useReviewData.ts'

type RenderedScorePaneProps = {
  jobId: string
  scoreVersion: number
  aiRevision: string
  highlightedElementIds: readonly string[]
  doubtfulElements: DoubtfulElements
  correctedElementIds: readonly string[]
  /** Shown in the note box as the reasons why a note is coloured. */
  openIssues: readonly ReviewIssueResponse[]
  otherChangeCount: number
  headerSlot: HTMLElement | null
  barSelection: BarSelection | null
  selectedPartIds: readonly string[]
  onClickBar: (click: { barIndex: number; isRange: boolean }) => void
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
  openIssues,
  otherChangeCount,
  headerSlot,
  barSelection,
  selectedPartIds,
  onClickBar,
}: RenderedScorePaneProps) {
  // Ticked at first: these are guesses, so they must not stay hidden until someone looks.
  const [showsAutomaticChanges, setShowsAutomaticChanges] = useState(true)
  const renderedScoreQuery = useRenderedScore({ jobId, scoreVersion, aiRevision })
  const sheetMistakeElementIds = useSheetMistakes({ jobId, scoreVersion }).data ?? NO_ELEMENT_IDS
  if (renderedScoreQuery.isError) {
    return <p role="alert">The score could not be drawn.</p>
  }
  if (renderedScoreQuery.data === undefined) {
    return <p>Drawing the score…</p>
  }
  const hasDoubts = Object.values(doubtfulElements).some((elements) => elements.length > 0)
  return (
    <>
      <PointableScore
        sheetMistakeElementIds={sheetMistakeElementIds}
        jobId={jobId}
        scoreVersion={scoreVersion}
        aiRevision={aiRevision}
        openIssues={openIssues}
        otherChangeCount={otherChangeCount}
        headerSlot={headerSlot}
        legend={
          <>
            {hasDoubts && (
              <span className={styles.doubtLegend}>Magenta notes and bars: doubtful.</span>
            )}
            {sheetMistakeElementIds.length > 0 && (
              <span className={styles.sheetMistakeLegend}>
                Teal notes: the sheet is wrong there.
              </span>
            )}
          </>
        }
      >
        <SelectableBars selection={barSelection} partIds={selectedPartIds} onClickBar={onClickBar}>
          <RenderedScoreView
            svgPages={renderedScoreQuery.data}
            highlightedElementIds={highlightedElementIds}
            doubtfulElements={doubtfulElements}
            correctedElementIds={showsAutomaticChanges ? correctedElementIds : NO_ELEMENT_IDS}
            sheetMistakeElementIds={sheetMistakeElementIds}
          />
        </SelectableBars>
      </PointableScore>
      <div className={styles.legend}>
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

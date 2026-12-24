import { RenderedScoreView } from './RenderedScoreView.tsx'
import styles from './RenderedScoreView.module.css'
import { useRenderedScore } from './useReviewData.ts'

type RenderedScorePaneProps = {
  jobId: string
  scoreVersion: number
  aiRevision: string
  highlightedElementIds: readonly string[]
  correctedElementIds: readonly string[]
}

/** The drawn score of one version, or what keeps it from being shown. */
export function RenderedScorePane({
  jobId,
  scoreVersion,
  aiRevision,
  highlightedElementIds,
  correctedElementIds,
}: RenderedScorePaneProps) {
  const renderedScoreQuery = useRenderedScore({ jobId, scoreVersion, aiRevision })
  if (renderedScoreQuery.isError) {
    return <p role="alert">The score could not be drawn.</p>
  }
  if (renderedScoreQuery.data === undefined) {
    return <p>Drawing the score…</p>
  }
  return (
    <>
      <RenderedScoreView
        svgPages={renderedScoreQuery.data}
        highlightedElementIds={highlightedElementIds}
        correctedElementIds={correctedElementIds}
      />
      {correctedElementIds.length > 0 && (
        <p className={styles.correctedLegend}>
          Orange notes were corrected automatically. Keep confirms a correction.
        </p>
      )}
    </>
  )
}

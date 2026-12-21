import { RenderedScoreView } from './RenderedScoreView.tsx'
import { useRenderedScore } from './useReviewData.ts'

type RenderedScorePaneProps = {
  jobId: string
  scoreVersion: number
  highlightedElementId: string | null
}

/** The drawn score of one version, or what keeps it from being shown. */
export function RenderedScorePane({
  jobId,
  scoreVersion,
  highlightedElementId,
}: RenderedScorePaneProps) {
  const renderedScoreQuery = useRenderedScore({ jobId, scoreVersion })
  if (renderedScoreQuery.isError) {
    return <p role="alert">The score could not be drawn.</p>
  }
  if (renderedScoreQuery.data === undefined) {
    return <p>Drawing the score…</p>
  }
  return (
    <RenderedScoreView
      svgPages={renderedScoreQuery.data}
      highlightedElementId={highlightedElementId}
    />
  )
}

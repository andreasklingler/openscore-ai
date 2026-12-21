import { useEffect, useRef } from 'react'

import styles from './RenderedScoreView.module.css'

type RenderedScoreViewProps = {
  svgPages: readonly string[]
  highlightedElementId: string | null
}

/** Find a drawn note, rest or measure by our element id, which Verovio keeps as `data-id`. */
function findDrawnElement({
  drawing,
  elementId,
}: {
  drawing: HTMLElement
  elementId: string
}): Element | null {
  return drawing.querySelector(`[data-id="${CSS.escape(elementId)}"]`)
}

// A data attribute instead of a CSS module class: the class names of CSS modules are typed as
// possibly missing, and the drawing's elements come from Verovio, not from React.
const HIGHLIGHT_ATTRIBUTE = 'data-highlighted'

function removeHighlights(drawing: HTMLElement): void {
  for (const highlightedElement of drawing.querySelectorAll(`[${HIGHLIGHT_ATTRIBUTE}]`)) {
    highlightedElement.removeAttribute(HIGHLIGHT_ATTRIBUTE)
  }
}

/**
 * The score drawn by Verovio, one SVG per drawn page, with the issue's note, rest or measure
 * highlighted and scrolled into view.
 *
 * The SVG is set as HTML: Verovio writes it from the MusicXML of our own backend and escapes
 * text such as lyrics, so it carries no markup from the upload.
 */
export function RenderedScoreView({ svgPages, highlightedElementId }: RenderedScoreViewProps) {
  const drawingRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const drawing = drawingRef.current
    if (drawing === null) {
      return
    }
    removeHighlights(drawing)
    if (highlightedElementId === null) {
      return
    }
    const drawnElement = findDrawnElement({ drawing, elementId: highlightedElementId })
    drawnElement?.setAttribute(HIGHLIGHT_ATTRIBUTE, 'true')
    drawnElement?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [svgPages, highlightedElementId])

  return (
    <div ref={drawingRef} className={styles.drawing} data-testid="rendered-score">
      {svgPages.map((svgPage, drawnPageIndex) => (
        // The drawn pages of one score version never change order, so the index is a stable key.
        <div
          key={drawnPageIndex}
          className={styles.drawnPage}
          dangerouslySetInnerHTML={{ __html: svgPage }}
        />
      ))}
    </div>
  )
}

import { type CSSProperties, useEffect, useRef } from 'react'

import { pageImageUrl } from '../../api/review.ts'
import type { PageHighlight } from './issueHighlights.ts'
import styles from './PageImageView.module.css'

type PageImageViewProps = {
  jobId: string
  pageNumber: number
  pageCount: number
  highlight: PageHighlight | null
  onShowPage: (pageNumber: number) => void
}

const PERCENT = 100

/** Place the highlight over the image in percent of the page, so any image size works. */
function highlightPlacement(highlight: PageHighlight): CSSProperties {
  if (highlight.kind === 'whole_page') {
    return { left: 0, top: 0, width: '100%', height: '100%' }
  }
  const { x0, y0, x1, y1 } = highlight.box
  return {
    left: `${x0 * PERCENT}%`,
    top: `${y0 * PERCENT}%`,
    width: `${(x1 - x0) * PERCENT}%`,
    height: `${(y1 - y0) * PERCENT}%`,
  }
}

/**
 * A text that changes only when the highlight moves. A new highlight object comes with every
 * render of the screen, so the scroll effect depends on this key instead: a poll that brings the
 * same issue back must not pull the user's scroll position back.
 */
function highlightPlaceKey(highlight: PageHighlight | null): string | null {
  if (highlight === null) {
    return null
  }
  if (highlight.kind === 'whole_page') {
    return `page ${highlight.pageNumber}`
  }
  const { x0, y0, x1, y1 } = highlight.box
  return `page ${highlight.pageNumber} box ${x0} ${y0} ${x1} ${y1}`
}

/** One page image of the uploaded sheet, with page buttons and the highlight of the issue. */
export function PageImageView({
  jobId,
  pageNumber,
  pageCount,
  highlight,
  onShowPage,
}: PageImageViewProps) {
  const highlightRef = useRef<HTMLDivElement>(null)
  const highlightOnThisPage = highlight?.pageNumber === pageNumber ? highlight : null
  const highlightPlace = highlightPlaceKey(highlightOnThisPage)

  function scrollHighlightIntoView(): void {
    highlightRef.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }

  // Scroll when the highlight moves, and again once the image has loaded: before that the
  // image has no height, so the highlight has no place to scroll to.
  useEffect(() => {
    // Only the ref is read, so the effect needs no other dependency than the highlight's place.
    scrollHighlightIntoView()
  }, [highlightPlace])

  return (
    <div className={styles.view}>
      <div className={styles.pageButtons}>
        <button type="button" disabled={pageNumber <= 1} onClick={() => onShowPage(pageNumber - 1)}>
          Previous page
        </button>
        <span>
          Page {pageNumber} of {pageCount}
        </span>
        <button
          type="button"
          disabled={pageNumber >= pageCount}
          onClick={() => onShowPage(pageNumber + 1)}
        >
          Next page
        </button>
      </div>
      <div className={styles.scrollArea}>
        <div className={styles.imageFrame}>
          <img
            className={styles.image}
            src={pageImageUrl({ jobId, pageNumber })}
            alt={`Page ${pageNumber} of the uploaded sheet`}
            onLoad={scrollHighlightIntoView}
          />
          {highlightOnThisPage !== null && (
            <div
              ref={highlightRef}
              className={styles.highlight}
              style={highlightPlacement(highlightOnThisPage)}
              data-testid="page-highlight"
              data-kind={highlightOnThisPage.kind}
            />
          )}
        </div>
      </div>
    </div>
  )
}

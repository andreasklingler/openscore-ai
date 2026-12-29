import { type CSSProperties, type RefObject, useEffect, useEffectEvent, useRef } from 'react'

import type { PageHighlight } from './issueHighlights.ts'
import styles from './PageImageView.module.css'

type PageImageViewProps = {
  imageUrl: string
  imageDescription: string
  pageNumber: number
  highlight: PageHighlight | null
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

/**
 * Call `onShownAgain` when a hidden element is back on the screen, as with a tab that is chosen
 * again. While it was hidden, nothing could be scrolled into view.
 */
function useWhenShownAgain(elementRef: RefObject<Element | null>, onShownAgain: () => void) {
  const handleShownAgain = useEffectEvent(onShownAgain)
  useEffect(() => {
    let wasHidden = false
    const observer = new ResizeObserver(([entry]) => {
      // A hidden element has no size.
      const isHidden = entry?.contentRect.height === 0
      if (wasHidden && !isHidden) {
        handleShownAgain()
      }
      wasHidden = isHidden
    })
    if (elementRef.current !== null) {
      observer.observe(elementRef.current)
    }
    return () => observer.disconnect()
  }, [elementRef])
}

/** One page image of an uploaded PDF, with the highlight of the issue. */
export function PageImageView({
  imageUrl,
  imageDescription,
  pageNumber,
  highlight,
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
  const scrollAreaRef = useRef<HTMLDivElement>(null)
  useWhenShownAgain(scrollAreaRef, scrollHighlightIntoView)

  return (
    <div ref={scrollAreaRef} className={styles.scrollArea}>
      <div className={styles.imageFrame}>
        <img
          className={styles.image}
          src={imageUrl}
          alt={imageDescription}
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
  )
}

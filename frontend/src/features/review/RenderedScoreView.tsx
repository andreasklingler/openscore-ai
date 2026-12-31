import { useContext, useEffect, useRef } from 'react'

import { ListeningContext } from '../../listening/listeningContext.ts'

import { type DoubtfulElements, markDoubts } from './doubtMarks.ts'
import { findDrawnElement, keepInView, removeAttributeFromAll } from './drawnElements.ts'

import styles from './RenderedScoreView.module.css'

type RenderedScoreViewProps = {
  svgPages: readonly string[]
  highlightedElementIds: readonly string[]
  doubtfulElements: DoubtfulElements
  /** Notes and rests that were corrected automatically and are not confirmed yet. */
  correctedElementIds: readonly string[]
  /** Notes marked as wrong on the sheet itself. */
  sheetMistakeElementIds: readonly string[]
}

// A data attribute instead of a CSS module class: the class names of CSS modules are typed as
// possibly missing, and the drawing's elements come from Verovio, not from React.
const HIGHLIGHT_ATTRIBUTE = 'data-highlighted'
const CORRECTED_ATTRIBUTE = 'data-corrected'
const SHEET_MISTAKE_ATTRIBUTE = 'data-sheet-mistake'
const PLAYING_ATTRIBUTE = 'data-playing'

/**
 * An SVG filter that puts a soft coloured halo behind the highlighted element, so a small note
 * head is found at a glance. RenderedScoreView.module.css refers to it by its id, which is
 * unique because the review screen shows one drawn score. CSS filter functions such as
 * `drop-shadow()` do not apply to the shapes inside an SVG in every browser.
 *
 * Its sizes are in the drawing's own units, so they follow `scale` in verovioScoreRenderer.ts:
 * at scale 60 a unit is about 0.06 screen pixels. The filter region leaves room for the halo
 * (dilate plus three blur widths) on every side of a single note.
 */
function HighlightHaloFilter() {
  return (
    <svg className={styles.filterDefinitions} aria-hidden="true" focusable="false">
      <filter id="score-highlight-halo" x="-150%" y="-50%" width="400%" height="200%">
        <feMorphology in="SourceAlpha" operator="dilate" radius="70" result="widened" />
        <feGaussianBlur in="widened" stdDeviation="40" result="blurred" />
        <feFlood className={styles.haloColor} result="color" />
        <feComposite in="color" in2="blurred" operator="in" result="halo" />
        <feMerge>
          <feMergeNode in="halo" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
    </svg>
  )
}

/**
 * The score drawn by Verovio, one SVG per drawn page, with the issue's note, rest or measure
 * highlighted and scrolled into view. Doubtful notes and bars are coloured, and notes and rests
 * corrected automatically are drawn in orange when `correctedElementIds` lists them.
 *
 * The SVG is set as HTML: Verovio writes it from the MusicXML of our own backend and escapes
 * text such as lyrics, so it carries no markup from the upload.
 */
export function RenderedScoreView({
  svgPages,
  highlightedElementIds,
  doubtfulElements,
  correctedElementIds,
  sheetMistakeElementIds,
}: RenderedScoreViewProps) {
  const drawingRef = useRef<HTMLDivElement>(null)
  /** The ids last scrolled to: a redraw of the same ones must not move the page. */
  const scrolledToRef = useRef('')
  const { soundingElementIds } = useContext(ListeningContext)

  // Marks the notes being played and moves the score along with them.
  useEffect(() => {
    const drawing = drawingRef.current
    if (drawing === null) {
      return
    }
    removeAttributeFromAll({ drawing, attribute: PLAYING_ATTRIBUTE })
    const drawnElements = soundingElementIds.flatMap(
      (elementId) => findDrawnElement({ drawing, elementId }) ?? [],
    )
    for (const drawnElement of drawnElements) {
      drawnElement.setAttribute(PLAYING_ATTRIBUTE, 'true')
    }
    if (drawnElements[0] !== undefined) {
      keepInView({ container: drawing, element: drawnElements[0] })
    }
  }, [svgPages, soundingElementIds])

  useEffect(() => {
    if (drawingRef.current !== null) {
      markDoubts({ drawing: drawingRef.current, doubtfulElements })
    }
  }, [svgPages, doubtfulElements])

  useEffect(() => {
    const drawing = drawingRef.current
    if (drawing === null) {
      return
    }
    removeAttributeFromAll({ drawing, attribute: SHEET_MISTAKE_ATTRIBUTE })
    for (const elementId of sheetMistakeElementIds) {
      findDrawnElement({ drawing, elementId })?.setAttribute(SHEET_MISTAKE_ATTRIBUTE, 'true')
    }
  }, [svgPages, sheetMistakeElementIds])

  useEffect(() => {
    const drawing = drawingRef.current
    if (drawing === null) {
      return
    }
    removeAttributeFromAll({ drawing, attribute: CORRECTED_ATTRIBUTE })
    for (const elementId of correctedElementIds) {
      findDrawnElement({ drawing, elementId })?.setAttribute(CORRECTED_ATTRIBUTE, 'true')
    }
  }, [svgPages, correctedElementIds])

  useEffect(() => {
    const drawing = drawingRef.current
    if (drawing === null) {
      return
    }
    removeAttributeFromAll({ drawing, attribute: HIGHLIGHT_ATTRIBUTE })
    const drawnElements = highlightedElementIds.flatMap(
      (elementId) => findDrawnElement({ drawing, elementId }) ?? [],
    )
    for (const drawnElement of drawnElements) {
      drawnElement.setAttribute(HIGHLIGHT_ATTRIBUTE, 'true')
    }
    const highlightedKey = highlightedElementIds.join(' ')
    if (highlightedKey === '') {
      scrolledToRef.current = ''
    }
    if (drawnElements.length > 0 && highlightedKey !== scrolledToRef.current) {
      scrolledToRef.current = highlightedKey
      drawnElements[0]?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
    }
  }, [svgPages, highlightedElementIds])

  return (
    <div ref={drawingRef} className={styles.drawing} data-testid="rendered-score">
      <HighlightHaloFilter />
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

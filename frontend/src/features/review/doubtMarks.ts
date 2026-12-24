import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { splitByHandling } from './handledIssues.ts'
import { scoreHighlightIdsOfIssue } from './issueHighlights.ts'

/** What to colour in the drawn score: every open case, not only the selected one. */
export type DoubtfulElements = {
  /** Notes and rests the app is unsure about; drawn in the doubt colour. */
  noteIds: string[]
  /** Notes, rests or bars of a doubtful bar; their bar gets the doubt background. */
  barIds: string[]
}

export function doubtfulElementsOfIssues(
  openIssues: readonly ReviewIssueResponse[],
): DoubtfulElements {
  const { cases } = splitByHandling(openIssues)
  const noteCases = cases.filter((issue) => issue.level === 'element')
  const barCases = cases.filter((issue) => issue.level === 'measure')
  return {
    noteIds: noteCases.flatMap((issue) => scoreHighlightIdsOfIssue(issue)),
    barIds: barCases.flatMap((issue) => scoreHighlightIdsOfIssue(issue)),
  }
}

const NOTE_ATTRIBUTE = 'data-doubtful'
const STAFF_ATTRIBUTE = 'data-doubtful-bar'
const TINT_CLASS = 'doubtTint'
const SVG_NAMESPACE = 'http://www.w3.org/2000/svg'

/** The staves of one bar that a doubtful element stands on: its own, or all of a whole bar. */
function stavesOf(drawnElement: Element): Element[] {
  const ownStaff = drawnElement.closest('g.staff')
  if (ownStaff !== null) {
    return [ownStaff]
  }
  return [...drawnElement.querySelectorAll('g.staff')]
}

/** Put a background behind the five lines of one staff in one bar. */
function addTint(staff: Element): void {
  staff.setAttribute(STAFF_ATTRIBUTE, 'true')
  const staffLines = [...staff.querySelectorAll<SVGGraphicsElement>(':scope > path')]
  // Elements have a size only where the browser lays the drawing out, so not in tests.
  const lineBoxes = staffLines.flatMap((line) => ('getBBox' in line ? [line.getBBox()] : []))
  if (lineBoxes.length === 0) {
    return
  }
  const left = Math.min(...lineBoxes.map((box) => box.x))
  const top = Math.min(...lineBoxes.map((box) => box.y))
  const right = Math.max(...lineBoxes.map((box) => box.x + box.width))
  const bottom = Math.max(...lineBoxes.map((box) => box.y + box.height))
  const tint = document.createElementNS(SVG_NAMESPACE, 'rect')
  tint.setAttribute('class', TINT_CLASS)
  tint.setAttribute('x', String(left))
  tint.setAttribute('y', String(top))
  tint.setAttribute('width', String(right - left))
  tint.setAttribute('height', String(bottom - top))
  staff.prepend(tint)
}

export function removeDoubtMarks(drawing: HTMLElement): void {
  for (const tint of drawing.querySelectorAll(`.${TINT_CLASS}`)) {
    tint.remove()
  }
  for (const attribute of [NOTE_ATTRIBUTE, STAFF_ATTRIBUTE]) {
    for (const markedElement of drawing.querySelectorAll(`[${attribute}]`)) {
      markedElement.removeAttribute(attribute)
    }
  }
}

function findByElementId({
  drawing,
  elementId,
}: {
  drawing: HTMLElement
  elementId: string
}): Element | null {
  return drawing.querySelector(`[data-id="${CSS.escape(elementId)}"]`)
}

/** Colour the doubtful notes and bars of the drawn score, replacing any earlier colouring. */
export function markDoubts({
  drawing,
  doubtfulElements,
}: {
  drawing: HTMLElement
  doubtfulElements: DoubtfulElements
}): void {
  removeDoubtMarks(drawing)
  for (const elementId of doubtfulElements.noteIds) {
    findByElementId({ drawing, elementId })?.setAttribute(NOTE_ATTRIBUTE, 'true')
  }
  const doubtfulStaves = new Set(
    doubtfulElements.barIds.flatMap((elementId) => {
      const drawnElement = findByElementId({ drawing, elementId })
      return drawnElement === null ? [] : stavesOf(drawnElement)
    }),
  )
  doubtfulStaves.forEach(addTint)
}

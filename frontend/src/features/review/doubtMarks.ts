import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { findDrawnElement, removeAttributeFromAll } from './drawnElements.ts'
import { splitByHandling } from './handledIssues.ts'
import { scoreHighlightIdsOfIssue } from './issueHighlights.ts'

/** What to colour in the drawn score: every open case, not only the selected one. */
export type DoubtfulElements = {
  /** Notes and rests the app is unsure about; drawn in the doubt colour. */
  noteIds: string[]
  /** Notes, rests or bars of a doubtful bar; their staff gets the doubt background. */
  elementIdsInDoubtfulBars: string[]
  /** Doubtful bars with nothing drawn to name, by position in the drawing. */
  emptyBarStaves: StaffOfBar[]
}

export type StaffOfBar = {
  measureIndex: number
  staffIndex: number
}

function emptyBarStavesOf(issue: ReviewIssueResponse): StaffOfBar[] {
  const measureIndex = issue.measure_index
  if (measureIndex === null) {
    return []
  }
  return issue.empty_bar_staff_indexes.map((staffIndex) => ({ measureIndex, staffIndex }))
}

export function doubtfulElementsOfIssues(
  openIssues: readonly ReviewIssueResponse[],
): DoubtfulElements {
  const { cases } = splitByHandling(openIssues)
  const noteCases = cases.filter((issue) => issue.level === 'element')
  const barCases = cases.filter((issue) => issue.level === 'measure')
  const emptyBarCases = barCases.filter((issue) => emptyBarStavesOf(issue).length > 0)
  // An empty bar has only the id of the whole bar, which would colour every part.
  const otherBarCases = barCases.filter((issue) => !emptyBarCases.includes(issue))
  return {
    noteIds: noteCases.flatMap((issue) => scoreHighlightIdsOfIssue(issue)),
    elementIdsInDoubtfulBars: otherBarCases.flatMap((issue) => scoreHighlightIdsOfIssue(issue)),
    emptyBarStaves: emptyBarCases.flatMap(emptyBarStavesOf),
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

function markStaffAsDoubtful(staff: Element): void {
  staff.setAttribute(STAFF_ATTRIBUTE, 'true')
  tintStaff({ staff, className: TINT_CLASS })
}

/** Put a background behind the five lines of one staff in one bar. */
export function tintStaff({ staff, className }: { staff: Element; className: string }): void {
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
  tint.setAttribute('class', className)
  tint.setAttribute('x', String(left))
  tint.setAttribute('y', String(top))
  tint.setAttribute('width', String(right - left))
  tint.setAttribute('height', String(bottom - top))
  staff.prepend(tint)
}

function removeDoubtMarks(drawing: HTMLElement): void {
  for (const tint of drawing.querySelectorAll(`.${TINT_CLASS}`)) {
    tint.remove()
  }
  removeAttributeFromAll({ drawing, attribute: NOTE_ATTRIBUTE })
  removeAttributeFromAll({ drawing, attribute: STAFF_ATTRIBUTE })
}

/** The drawn staff at a position, counting bars in the order they are drawn. */
function findStaffOfBar({
  drawing,
  staffOfBar,
}: {
  drawing: HTMLElement
  staffOfBar: StaffOfBar
}): Element | null {
  const drawnBar = drawing.querySelectorAll('g.measure')[staffOfBar.measureIndex]
  return drawnBar?.querySelectorAll(':scope > g.staff')[staffOfBar.staffIndex] ?? null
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
    findDrawnElement({ drawing, elementId })?.setAttribute(NOTE_ATTRIBUTE, 'true')
  }
  const stavesOfElements = doubtfulElements.elementIdsInDoubtfulBars.flatMap((elementId) => {
    const drawnElement = findDrawnElement({ drawing, elementId })
    return drawnElement === null ? [] : stavesOf(drawnElement)
  })
  const emptyStaves = doubtfulElements.emptyBarStaves.flatMap(
    (staffOfBar) => findStaffOfBar({ drawing, staffOfBar }) ?? [],
  )
  const doubtfulStaves = new Set([...stavesOfElements, ...emptyStaves])
  doubtfulStaves.forEach(markStaffAsDoubtful)
}

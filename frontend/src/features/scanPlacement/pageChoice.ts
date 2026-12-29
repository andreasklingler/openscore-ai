import type { PagePlacementRequest, PageSuggestionResponse } from '../../api/apiClient.ts'

/** What the user says one page of a scan is. Bars are counted from 1, as the user sees them. */
export type PageChoice = {
  pageNumber: number
  isIncluded: boolean
  kind: 'replaces' | 'adds'
  fromBar: number
  replacedBarCount: number
}

/** The suggestion as the preset choice; a page the app is not sure of is left out. */
export function suggestedPageChoice({
  page,
  scoreBarCount,
}: {
  page: PageSuggestionResponse
  scoreBarCount: number
}): PageChoice {
  const isBetterVersion = page.kind === 'better_version'
  const barsFromThere = scoreBarCount - page.first_bar_index
  return {
    pageNumber: page.page_number,
    isIncluded: page.kind !== 'not_sure',
    kind: isBetterVersion ? 'replaces' : 'adds',
    fromBar: page.first_bar_index + 1,
    replacedBarCount: Math.min(page.bar_count, barsFromThere),
  }
}

/** Whether the bars the choice names are in the score, or right after it. */
export function isPossibleChoice({
  choice,
  scoreBarCount,
}: {
  choice: PageChoice
  scoreBarCount: number
}): boolean {
  const firstBarIndex = choice.fromBar - 1
  const isStartABarNumber = Number.isInteger(choice.fromBar) && firstBarIndex >= 0
  if (!isStartABarNumber) {
    return false
  }
  if (choice.kind === 'adds') {
    return firstBarIndex <= scoreBarCount
  }
  const isReplacingBars = Number.isInteger(choice.replacedBarCount) && choice.replacedBarCount >= 1
  return isReplacingBars && firstBarIndex + choice.replacedBarCount <= scoreBarCount
}

export function pagePlacement(choice: PageChoice): PagePlacementRequest {
  return {
    page_number: choice.pageNumber,
    first_bar_index: choice.fromBar - 1,
    replaced_bar_count: choice.kind === 'replaces' ? choice.replacedBarCount : 0,
  }
}

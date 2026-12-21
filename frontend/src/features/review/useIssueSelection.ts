import { useState } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import {
  issueIdAfterDecision,
  type IssueStep,
  neighbourIssueId,
  selectedIssueOf,
} from './issueSelection.ts'

const FIRST_PAGE_NUMBER = 1

export type DecisionOutcome = {
  decidedIssueId: string
  openIssuesAfter: readonly ReviewIssueResponse[]
}

/**
 * Which issue is selected and which page image is shown. Selecting an issue shows its page;
 * the page buttons browse other pages until the next selection.
 */
export function useIssueSelection(openIssues: readonly ReviewIssueResponse[]) {
  const [selectedIssueId, setSelectedIssueId] = useState<string | null>(null)
  const [browsedPageNumber, setBrowsedPageNumber] = useState<number | null>(null)

  const selectedIssue = selectedIssueOf({ openIssues, selectedIssueId })
  const shownPageNumber = browsedPageNumber ?? selectedIssue?.page_number ?? FIRST_PAGE_NUMBER

  function selectIssue(issueId: string | null): void {
    setSelectedIssueId(issueId)
    setBrowsedPageNumber(null)
  }

  function selectNeighbourIssue(step: IssueStep): void {
    if (selectedIssue === null) {
      return
    }
    const neighbourId = neighbourIssueId({
      openIssues,
      currentIssueId: selectedIssue.issue_id,
      step,
    })
    if (neighbourId !== null) {
      selectIssue(neighbourId)
    }
  }

  function selectIssueAfterDecision({ decidedIssueId, openIssuesAfter }: DecisionOutcome): void {
    selectIssue(
      issueIdAfterDecision({ openIssuesBefore: openIssues, decidedIssueId, openIssuesAfter }),
    )
  }

  return {
    selectedIssue,
    shownPageNumber,
    selectIssue,
    selectNeighbourIssue,
    selectIssueAfterDecision,
    showPage: setBrowsedPageNumber,
  }
}

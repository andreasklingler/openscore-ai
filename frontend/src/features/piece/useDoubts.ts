import { useMemo, useState } from 'react'

import type { DecisionKind, JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { availableIssueActions } from '../review/availableIssueActions.ts'
import { doubtfulElementsOfIssues } from '../review/doubtMarks.ts'
import { casesFirst } from '../review/handledIssues.ts'
import { issuesOfPart, partNamesOfIssues } from '../review/partFilter.ts'
import type { ReviewShortcut } from '../review/reviewShortcuts.ts'
import { useIssueSelection } from '../review/useIssueSelection.ts'
import { useReviewActions } from '../review/useReviewActions.ts'
import { useReviewShortcuts } from '../review/useReviewShortcuts.ts'

type DoubtsInput = {
  job: JobResponse
  reviewState: ReviewStateResponse
  /** Whether the selected doubt and its buttons are on the screen. */
  areDoubtsShown: boolean
}

/** The open doubts of a score: which one is selected, and what the user decides about it. */
export function useDoubts({ job, reviewState, areDoubtsShown }: DoubtsInput) {
  const [chosenPartName, setChosenPartName] = useState<string | null>(null)
  const partNames = partNamesOfIssues(reviewState.open_issues)
  // A part whose last issue is gone is forgotten, so a later one does not narrow the list again.
  if (chosenPartName !== null && !partNames.includes(chosenPartName)) {
    setChosenPartName(null)
  }
  const openIssues = casesFirst(
    issuesOfPart({ openIssues: reviewState.open_issues, partName: chosenPartName }),
  )
  // All of them, so that choosing a part in the list does not hide doubts in the score.
  const doubtfulElements = useMemo(
    () => doubtfulElementsOfIssues(reviewState.open_issues),
    [reviewState.open_issues],
  )
  const selection = useIssueSelection(openIssues)
  const reviewActions = useReviewActions(job.id)

  const { selectedIssue } = selection
  // Decisions and retries need `ready_for_review`; the backend answers 409 otherwise.
  const isReadyForDecisions =
    job.state === 'ready_for_review' &&
    reviewState.job_state === 'ready_for_review' &&
    !reviewActions.isPending

  function decideSelectedIssue(kind: DecisionKind, fixIndex?: number): void {
    if (selectedIssue === null) {
      return
    }
    const decidedIssueId = selectedIssue.issue_id
    reviewActions.decideIssue(
      { issueId: decidedIssueId, kind, scoreVersion: reviewState.score_version, fixIndex },
      {
        onSuccess: (reviewStateAfter) =>
          selection.selectIssueAfterDecision({
            decidedIssueId,
            openIssuesAfter: casesFirst(
              issuesOfPart({
                openIssues: reviewStateAfter.open_issues,
                partName: chosenPartName,
              }),
            ),
          }),
      },
    )
  }

  /** Choosing a part selects an issue again, so that both views show what the list selects. */
  function choosePart(partName: string | null): void {
    const issuesShown = casesFirst(issuesOfPart({ openIssues: reviewState.open_issues, partName }))
    const issueStillShown = issuesShown.find((issue) => issue.issue_id === selectedIssue?.issue_id)
    setChosenPartName(partName)
    selection.selectIssue((issueStillShown ?? issuesShown[0])?.issue_id ?? null)
  }

  function runShortcut(shortcut: ReviewShortcut): void {
    if (shortcut === 'next_issue') {
      selection.selectNeighbourIssue('next')
      return
    }
    if (shortcut === 'previous_issue') {
      selection.selectNeighbourIssue('previous')
      return
    }
    const canDecide = areDoubtsShown && isReadyForDecisions
    if (selectedIssue === null || !canDecide) {
      return
    }
    const { canAccept, canKeep } = availableIssueActions(selectedIssue)
    if (shortcut === 'accept' && canAccept) {
      decideSelectedIssue('accept')
    }
    if (shortcut === 'keep' && canKeep) {
      decideSelectedIssue('keep')
    }
  }

  useReviewShortcuts(runShortcut)

  return {
    openIssues,
    partNames,
    chosenPartName,
    choosePart,
    selection,
    doubtfulElements,
    isReadyForDecisions,
    decideSelectedIssue,
    retryPage: reviewActions.retryPage,
    actionError: reviewActions.actionError,
  }
}

export type Doubts = ReturnType<typeof useDoubts>

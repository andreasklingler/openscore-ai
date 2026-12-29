import type { ReviewStateResponse } from '../../api/apiClient.ts'
import { CurrentIssue } from '../review/CurrentIssue.tsx'
import { splitByHandling } from '../review/handledIssues.ts'
import { IssueActions } from '../review/IssueActions.tsx'
import { pageHighlightOfIssue } from '../review/issueHighlights.ts'
import { IssuePanel } from '../review/IssuePanel.tsx'
import { PartSheetPane } from '../review/PartSheetPane.tsx'
import { UploadedSheet } from './UploadedSheet.tsx'
import type { Doubts } from './useDoubts.ts'

type DoubtsTabProps = {
  jobId: string
  pageCount: number
  reviewState: ReviewStateResponse
  doubts: Doubts
}

/** The selected doubt with its buttons and its spot on the sheet, then the list of all doubts. */
export function DoubtsTab({ jobId, pageCount, reviewState, doubts }: DoubtsTabProps) {
  const { selection } = doubts
  const { selectedIssue } = selection
  return (
    <>
      {selectedIssue !== null && (
        <>
          <CurrentIssue issue={selectedIssue}>
            <IssueActions
              issue={selectedIssue}
              isDisabled={!doubts.isReadyForDecisions}
              onAccept={() => doubts.decideSelectedIssue('accept')}
              onAcceptOtherFix={(fixIndex) => doubts.decideSelectedIssue('accept', fixIndex)}
              onKeep={() => doubts.decideSelectedIssue('keep')}
              onRetryPage={doubts.retryPage}
            />
          </CurrentIssue>
          <UploadedSheet
            jobId={jobId}
            pageCount={pageCount}
            shownPageNumber={selection.shownPageNumber}
            onShowPage={selection.showPage}
            highlight={pageHighlightOfIssue(selectedIssue)}
          />
          {selectedIssue.part_sheet_place != null && (
            <PartSheetPane jobId={jobId} place={selectedIssue.part_sheet_place} />
          )}
        </>
      )}
      <IssuePanel
        openIssues={doubts.openIssues}
        openIssueCount={splitByHandling(reviewState.open_issues).cases.length}
        partNames={doubts.partNames}
        chosenPartName={doubts.chosenPartName}
        onChoosePart={doubts.choosePart}
        selectedIssue={selectedIssue}
        onSelectIssue={selection.selectIssue}
      />
    </>
  )
}

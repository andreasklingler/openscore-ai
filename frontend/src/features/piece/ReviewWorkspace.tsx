import { useMemo, useState } from 'react'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { Notice } from '../../components/Notice.tsx'
import { TabbedPanel } from '../../components/TabbedPanel.tsx'
import { describeAiCost } from '../../lib/jobAiCostText.ts'
import { CheckButton } from '../checks/CheckButton.tsx'
import { CheckProgressLine } from '../checks/CheckProgressLine.tsx'
import { DroppedProposalsNote } from '../checks/DroppedProposalsNote.tsx'
import { ProposalList } from '../checks/ProposalList.tsx'
import { reviewedScoreOf } from '../checks/reviewedScore.ts'
import { HistoryList } from '../history/HistoryList.tsx'
import { PartSheets } from '../partSheets/PartSheets.tsx'
import { barIndicesOf } from '../review/barSelection.ts'
import { pageHighlightOfIssue, scoreHighlightIdsOfIssue } from '../review/issueHighlights.ts'
import {
  describePagesBeingReadAgain,
  pageNumbersBeingReadAgain,
} from '../review/pagesBeingReadAgain.ts'
import { RenderedScorePane } from '../review/RenderedScorePane.tsx'
import { ReviewPane } from '../review/ReviewPane.tsx'
import { useOtherChanges } from '../review/useOtherChanges.ts'
import { DoubtsTab } from './DoubtsTab.tsx'
import { ScoreHeader } from './ScoreHeader.tsx'
import { SelectionBar } from './SelectionBar.tsx'
import { useBarSelection } from './useBarSelection.ts'
import { WholeScoreDoubts } from './WholeScoreDoubts.tsx'
import styles from './ReviewWorkspace.module.css'
import { UploadedSheet } from './UploadedSheet.tsx'
import { useDoubts } from './useDoubts.ts'

const DOUBTS_TAB = 'Doubts'

type ReviewWorkspaceProps = {
  job: JobResponse
  reviewState: ReviewStateResponse
}

/**
 * The loaded piece: notices, then the score, and beside it the panel with the scans, the doubts
 * and the history.
 */
export function ReviewWorkspace({ job, reviewState }: ReviewWorkspaceProps) {
  const [panelView, setPanelView] = useState({ tabName: DOUBTS_TAB, isOpen: true })
  // A and K decide a doubt, so they work only while its buttons can be seen.
  const areDoubtsShown = panelView.isOpen && panelView.tabName === DOUBTS_TAB
  const barSelection = useBarSelection()
  const doubts = useDoubts({ job, reviewState, areDoubtsShown })
  const [headerSlot, setHeaderSlot] = useState<HTMLElement | null>(null)

  // One note can have several doubts.
  const colouredNoteCount = new Set(doubts.doubtfulElements.noteIds).size

  function showDoubt(issueId: string): void {
    // The list may be narrowed to another part than the doubt's.
    doubts.choosePart(null)
    doubts.selection.selectIssue(issueId)
    setPanelView({ tabName: DOUBTS_TAB, isOpen: true })
  }
  const otherChanges = useOtherChanges({ jobId: job.id, scoreVersion: reviewState.score_version })
  const { selection } = doubts
  const { selectedIssue } = selection
  const highlightedElementIds = useMemo(
    () => (selectedIssue === null ? [] : scoreHighlightIdsOfIssue(selectedIssue)),
    [selectedIssue],
  )
  const retriedPageNumbers = pageNumbersBeingReadAgain(job)
  const pageCount = job.page_count ?? job.pages.length

  return (
    <>
      {retriedPageNumbers.length > 0 && (
        <Notice tone="info" role="status">
          {describePagesBeingReadAgain(retriedPageNumbers)}
        </Notice>
      )}
      {reviewState.is_checking_part_sheets && (
        <Notice tone="info" role="status">
          The AI is checking a part sheet against the score. Some issues may still disappear.
        </Notice>
      )}
      {reviewState.is_rechecking && (
        <Notice tone="info" role="status">
          The score is still being checked. Suggestions and some issues come back when it is done.
        </Notice>
      )}
      {doubts.actionError !== null && (
        <Notice tone="error" role="alert">
          {doubts.actionError}
        </Notice>
      )}
      <ScoreHeader
        jobId={job.id}
        colouredNoteCount={colouredNoteCount}
        canDownload={job.state === 'ready_for_review'}
        failedPageNumbers={reviewState.failed_page_numbers}
        onSlotChange={setHeaderSlot}
      />
      <div className={styles.layout}>
        <div className={styles.mainArea}>
          <CheckProgressLine jobId={job.id} scoreVersion={reviewState.score_version} />
          <WholeScoreDoubts openIssues={reviewState.open_issues} onSelectIssue={showDoubt} />
          <ReviewPane title="Transcribed score">
            <RenderedScorePane
              jobId={job.id}
              scoreVersion={reviewState.score_version}
              aiRevision={reviewState.ai_revision}
              highlightedElementIds={highlightedElementIds}
              doubtfulElements={doubts.doubtfulElements}
              correctedElementIds={reviewState.corrected_element_ids}
              openIssues={reviewState.open_issues}
              otherChangeCount={otherChanges.changeCount}
              headerSlot={headerSlot}
              barSelection={barSelection.bars}
              selectedPartIds={barSelection.partIds}
              onClickBar={barSelection.clickBar}
            />
          </ReviewPane>
          {barSelection.bars !== null && (
            <SelectionBar
              jobId={job.id}
              selection={barSelection.bars}
              partIds={barSelection.partIds}
              onChangePartIds={barSelection.setPartIds}
              onClear={barSelection.clear}
            >
              <CheckButton
                // A new selection starts afresh, without the last error.
                key={`${barIndicesOf(barSelection.bars)}-${barSelection.partIds}`}
                jobId={job.id}
                review={reviewedScoreOf(reviewState)}
                barIndices={barIndicesOf(barSelection.bars)}
                partIds={barSelection.partIds}
              />
            </SelectionBar>
          )}
        </div>
        <TabbedPanel
          label="Piece"
          view={panelView}
          onChangeView={setPanelView}
          tabs={[
            {
              name: DOUBTS_TAB,
              content: (
                <>
                  <ProposalList
                    jobId={job.id}
                    scoreVersion={reviewState.score_version}
                    canChange={doubts.isReadyForDecisions}
                    prepareChange={otherChanges.prepareChange}
                  />
                  <DoubtsTab
                    jobId={job.id}
                    pageCount={pageCount}
                    reviewState={reviewState}
                    doubts={doubts}
                  />
                </>
              ),
            },
            {
              name: 'Scans',
              content: (
                <>
                  <UploadedSheet
                    jobId={job.id}
                    pageCount={pageCount}
                    shownPageNumber={selection.shownPageNumber}
                    onShowPage={selection.showPage}
                    highlight={selectedIssue === null ? null : pageHighlightOfIssue(selectedIssue)}
                  />
                  <PartSheets jobId={job.id} />
                </>
              ),
            },
            {
              name: 'History',
              content: (
                <>
                  <DroppedProposalsNote jobId={job.id} scoreVersion={reviewState.score_version} />
                  <HistoryList
                    jobId={job.id}
                    scoreVersion={reviewState.score_version}
                    canChange={doubts.isReadyForDecisions}
                    prepareChange={otherChanges.prepareChange}
                  />
                </>
              ),
            },
          ]}
          footer={<p className={styles.aiCost}>{describeAiCost(job)}</p>}
        />
      </div>
    </>
  )
}

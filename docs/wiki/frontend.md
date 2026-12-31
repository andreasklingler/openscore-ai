# Frontend

[Back to the overview](README.md) · Spec: [visual design](../spec/visual-design.md)

React with TanStack Query. [`App`](../../frontend/src/app/App.tsx) picks a page from the address;
links load the page anew.

```mermaid
flowchart TD
    app[App] --> start["/ : StartPage"]
    app --> confirm["/jobs/id/check : ConfirmPage"]
    app --> review["/jobs/id/review : ReviewPage"]
    start --> api[src/api]
    confirm --> api
    review --> api
```

## API layer

All requests go through [src/api](../../frontend/src/api). [`apiClient`](../../frontend/src/api/apiClient.ts)
is typed by [generatedSchema.ts](../../frontend/src/api/generatedSchema.ts), which is generated
from the backend's OpenAPI schema ([openapi_schema_export.py](../../backend/app/openapi_schema_export.py)).
CI fails when the two differ.

## Start page

[`StartPage`](../../frontend/src/app/StartPage.tsx) → [`UploadPage`](../../frontend/src/features/jobs/UploadPage.tsx):

- [`UploadForm`](../../frontend/src/features/jobs/UploadForm.tsx) calls [`uploadPdf`](../../frontend/src/api/jobs.ts).
- [`Library`](../../frontend/src/features/library/Library.tsx) is the list of pieces: a search over
  title, composer, first words and file name, and filters for choir, instruments, tags and open
  notes ([`filtersOfEntry`](../../frontend/src/features/library/pieceFilter.ts)). What a piece is
  found by comes from `GET /api/v1/library`; the user changes it with
  [`PieceLabelsForm`](../../frontend/src/features/library/PieceLabelsForm.tsx). A card plays its
  whole piece with [`usePiecePlayer`](../../frontend/src/features/listen/usePiecePlayer.ts).
- [`JobList`](../../frontend/src/features/jobs/JobList.tsx) uses
  [`useJobs`](../../frontend/src/features/jobs/useJobs.ts), which asks every 2 seconds while a
  job is in progress. There is no push from the server.
- [`JobDetails`](../../frontend/src/features/jobs/JobDetails.tsx) shows the next action. Each job is a piece
  on screen. Its coloured note count is stored by the review service at every check, so the list
  never checks a score itself.

A reviewable job's card (behind a button) and the Scans tab of the review show the added scans: upload (PDF, JPG or
PNG), state, removal, and for a read scan the confirmation of which part it is
([`PartSheets`](../../frontend/src/features/partSheets/PartSheets.tsx) on the card,
[`PartSheetPanel`](../../frontend/src/features/partSheets/PartSheetPanel.tsx) in the tab, [`usePartSheets`](../../frontend/src/features/partSheets/usePartSheets.ts)).
A read scan can also be added to the score: [`AddScanToScore`](../../frontend/src/features/scanPlacement/AddScanToScore.tsx) shows
per page the suggested bars for the user to adapt; [`TakeScanOut`](../../frontend/src/features/scanPlacement/TakeScanOut.tsx) takes it out again.

In the review, an issue that comes from a part sheet shows that sheet's page below the uploaded
sheet's page ([`PartSheetPane`](../../frontend/src/features/review/PartSheetPane.tsx)).

## Download

`/jobs/<job id>/download` ([`DownloadPage`](../../frontend/src/features/share/DownloadPage.tsx)) is what
the review screen's Download button opens. [`DownloadPanel`](../../frontend/src/features/share/DownloadPanel.tsx)
has a tab for the score files ([`ExportLinks`](../../frontend/src/features/export/ExportLinks.tsx)) and one
for the voice sheets ([`VoiceSheetsForm`](../../frontend/src/features/share/VoiceSheetsForm.tsx)). The sheets
are plain links to the backend; the panel warns about chosen voices with places still to decide
([doubtfulVoices.ts](../../frontend/src/features/share/doubtfulVoices.ts)). Above the tabs,
[`TransposeCard`](../../frontend/src/features/share/TransposeCard.tsx) picks the transposition that
every link below carries.

## Confirm page

[`ConfirmPage`](../../frontend/src/features/confirm/ConfirmPage.tsx) loads job and survey
([`useConfirmData`](../../frontend/src/features/confirm/useConfirmData.ts)), shows the surveyed
page beside [`ChoiceFormView`](../../frontend/src/features/confirm/ChoiceFormView.tsx), and sends
the answers ([`confirmReadingChoice`](../../frontend/src/api/readingChoice.ts)). The form's logic
is in [readingChoiceForm.ts](../../frontend/src/features/confirm/readingChoiceForm.ts).

## Review page

```mermaid
flowchart TD
    page[ReviewPage] --> data[Job and review state]
    data --> workspace[ReviewWorkspace]
    workspace --> score[Score drawn by Verovio]
    workspace --> panel[Side panel: Doubts, Scans, History]
```

| Part | Code |
|---|---|
| Loading and polling during a retry | [`useReviewState`](../../frontend/src/features/review/useReviewData.ts), [`useRenderedScore`](../../frontend/src/features/review/useReviewData.ts) |
| Layout and wiring | [`ReviewWorkspace`](../../frontend/src/features/piece/ReviewWorkspace.tsx) |
| The panel with its tabs | [`TabbedPanel`](../../frontend/src/components/TabbedPanel.tsx), [`DoubtsTab`](../../frontend/src/features/piece/DoubtsTab.tsx) |
| Selecting and deciding doubts | [`useDoubts`](../../frontend/src/features/piece/useDoubts.ts) |
| Selecting bars | [`SelectableBars`](../../frontend/src/features/review/SelectableBars.tsx), [`SelectionBar`](../../frontend/src/features/piece/SelectionBar.tsx) |
| Checking selected bars, proposals | [`CheckButton`](../../frontend/src/features/checks/CheckButton.tsx), [`TellForm`](../../frontend/src/features/checks/TellForm.tsx), [`ProposalList`](../../frontend/src/features/checks/ProposalList.tsx), [checksApi.ts](../../frontend/src/features/checks/checksApi.ts) |
| Selected issue | [`useIssueSelection`](../../frontend/src/features/review/useIssueSelection.ts) |
| Colouring every doubtful note and bar | [`markDoubts`](../../frontend/src/features/review/doubtMarks.ts) |
| What to highlight | [`pageHighlightOfIssue`](../../frontend/src/features/review/issueHighlights.ts), [`scoreHighlightIdsOfIssue`](../../frontend/src/features/review/issueHighlights.ts) |
| Drawing the score in the browser | [`renderMusicXmlAsSvgPages`](../../frontend/src/features/review/verovioScoreRenderer.ts) |
| Accept, keep, retry | [`useReviewActions`](../../frontend/src/features/review/useReviewActions.ts), [api/review.ts](../../frontend/src/api/review.ts) |
| Keyboard shortcuts | [reviewShortcuts.ts](../../frontend/src/features/review/reviewShortcuts.ts) |
| Download links, during and after the review | [`ExportLinks`](../../frontend/src/features/export/ExportLinks.tsx) |

The element ids in the MusicXML survive Verovio's drawing, which is how an issue finds its note
in the drawn score.

The score's header has "Add scan" and, while a read scan waits to be placed, "1 scan to place"
([`ScanHeaderButtons`](../../frontend/src/features/partSheets/ScanHeaderButtons.tsx)); both open the Scans tab.

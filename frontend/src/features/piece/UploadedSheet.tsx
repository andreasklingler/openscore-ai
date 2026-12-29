import { pageImageUrl } from '../../api/review.ts'
import type { PageHighlight } from '../review/issueHighlights.ts'
import { PageButtons } from '../review/PageButtons.tsx'
import { PageImageView } from '../review/PageImageView.tsx'
import { ReviewPane } from '../review/ReviewPane.tsx'

type UploadedSheetProps = {
  jobId: string
  pageCount: number
  shownPageNumber: number
  onShowPage: (pageNumber: number) => void
  /** The spot of the selected doubt. */
  highlight: PageHighlight | null
}

/** One page of the uploaded sheet, with buttons to browse the others. */
export function UploadedSheet({
  jobId,
  pageCount,
  shownPageNumber,
  onShowPage,
  highlight,
}: UploadedSheetProps) {
  return (
    <ReviewPane
      title="Uploaded sheet"
      headerControls={
        <PageButtons pageNumber={shownPageNumber} pageCount={pageCount} onShowPage={onShowPage} />
      }
    >
      <PageImageView
        imageUrl={pageImageUrl({ jobId, pageNumber: shownPageNumber })}
        imageDescription={`Page ${shownPageNumber} of the uploaded sheet`}
        pageNumber={shownPageNumber}
        highlight={highlight}
      />
    </ReviewPane>
  )
}

import { partSheetPageImageUrl } from '../../api/partSheets.ts'
import type { PartSheetPlaceResponse } from '../../api/apiClient.ts'
import { PageImageView } from './PageImageView.tsx'
import { ReviewPane } from './ReviewPane.tsx'

type PartSheetPaneProps = {
  jobId: string
  place: PartSheetPlaceResponse
}

/** The page of the part sheet with the passage an issue is about, beside the score's page. */
export function PartSheetPane({ jobId, place }: PartSheetPaneProps) {
  const { source_number: sourceNumber, page_number: pageNumber, file_name: fileName } = place
  return (
    <ReviewPane title={`Part sheet: ${fileName}`}>
      <PageImageView
        imageUrl={partSheetPageImageUrl({ jobId, sourceNumber, pageNumber })}
        imageDescription={`Page ${pageNumber} of the part sheet ${fileName}`}
        pageNumber={pageNumber}
        highlight={{ kind: 'box', pageNumber, box: place.box }}
      />
    </ReviewPane>
  )
}

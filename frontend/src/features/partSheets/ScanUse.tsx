import type { PartSheetResponse } from '../../api/apiClient.ts'
import { AddScanToScore } from '../scanPlacement/AddScanToScore.tsx'
import { TakeScanOut } from '../scanPlacement/TakeScanOut.tsx'

type ScanUseProps = {
  jobId: string
  partSheet: PartSheetResponse
}

/** A scan can be taken out of the score, or added while it does not check a part. */
export function ScanUse({ jobId, partSheet }: ScanUseProps) {
  const scan = { jobId, sourceNumber: partSheet.source_number }
  if (partSheet.is_in_score) {
    return <TakeScanOut scan={scan} fileName={partSheet.upload_file_name} />
  }
  if (partSheet.matched_part_id !== null) {
    return null
  }
  return <AddScanToScore scan={scan} fileName={partSheet.upload_file_name} />
}

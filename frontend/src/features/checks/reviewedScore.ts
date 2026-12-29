import type { ReviewStateResponse } from '../../api/apiClient.ts'

/** What of the review changes which bars are in doubt. */
export type ReviewedScore = {
  scoreVersion: number
  aiRevision: string
  isRechecking: boolean
  isCheckingPartSheets: boolean
}

export function reviewedScoreOf(reviewState: ReviewStateResponse): ReviewedScore {
  return {
    scoreVersion: reviewState.score_version,
    aiRevision: reviewState.ai_revision,
    isRechecking: reviewState.is_rechecking,
    isCheckingPartSheets: reviewState.is_checking_part_sheets,
  }
}

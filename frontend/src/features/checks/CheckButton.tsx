import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { type CheckSelection, estimateCheck, startCheck } from './checksApi.ts'
import type { ReviewedScore } from './reviewedScore.ts'
import { checkEstimateQueryKey, checksQueryKey } from '../../lib/queryKeys.ts'
import { Button } from '../../components/Button.tsx'
import { describeCheckButton, describeCompareButton } from './checkText.ts'
import { useChecks } from './useChecks.ts'

/** A part sheet the selected bars can be compared with. */
export type ComparedSheet = {
  sourceNumber: number
  name: string
  partId: string
}

type CheckButtonProps = Omit<CheckSelection, 'sheetSourceNumber'> & {
  review: ReviewedScore
  /** Set for a button that compares with this sheet instead of checking the doubts. */
  sheet: ComparedSheet | null
}

/** Starts the AI on the selected bars, showing the estimated cost first. */
export function CheckButton({ jobId, review, barIndices, partIds, sheet }: CheckButtonProps) {
  const queryClient = useQueryClient()
  const { scoreVersion } = review
  const sheetSourceNumber = sheet?.sourceNumber ?? null
  const selection = { jobId, barIndices, partIds, sheetSourceNumber }
  const estimate = useQuery({
    queryKey: [
      ...checkEstimateQueryKey({ jobId, scoreVersion }),
      review,
      sheet,
      barIndices,
      partIds,
    ],
    queryFn: () => estimateCheck(selection),
  })
  const isRunning = useChecks({ jobId, scoreVersion }).data?.progress?.state === 'running'
  const start = useMutation({
    mutationFn: () => startCheck(selection),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: checksQueryKey({ jobId, scoreVersion }) }),
  })
  if (estimate.isError) {
    return (
      <span>
        The cost of a check could not be estimated.{' '}
        <Button variant="secondary" onClick={() => void estimate.refetch()}>
          Retry
        </Button>
      </span>
    )
  }
  if (estimate.data === undefined) {
    return null
  }
  const hasDoubtToCheck = estimate.data.is_ai_enabled && estimate.data.bar_count > 0
  const canStart = hasDoubtToCheck && !isRunning && !start.isPending && !review.isRechecking
  return (
    <>
      <Button
        variant={sheet === null ? 'primary' : 'secondary'}
        disabled={!canStart}
        onClick={() => start.mutate()}
      >
        {sheet === null
          ? describeCheckButton(estimate.data)
          : describeCompareButton({ estimate: estimate.data, sheetName: sheet.name })}
      </Button>
      {start.error !== null && <span role="alert">{start.error.message}</span>}
    </>
  )
}

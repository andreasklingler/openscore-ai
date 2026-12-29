import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { type CheckBasis, type CheckSelection, estimateCheck, startCheck } from './checksApi.ts'
import type { ReviewedScore } from './reviewedScore.ts'
import { checkEstimateQueryKey, checksQueryKey } from '../../lib/queryKeys.ts'
import { Button } from '../../components/Button.tsx'
import { describeCheckButton } from './checkText.ts'
import { useChecks } from './useChecks.ts'

type CheckButtonProps = CheckSelection & {
  review: ReviewedScore
}

/** What the estimate depends on; the words of a fact change neither the bars nor the cost. */
function estimateKeyOfBasis(basis: CheckBasis) {
  switch (basis.kind) {
    case 'doubts':
      return [basis.kind]
    case 'sheet':
      return [basis.kind, basis.sourceNumber]
    case 'fact':
      return [basis.kind, basis.sameAsBarIndex]
  }
}

/** Starts the AI on the selected bars, showing the estimated cost first. */
export function CheckButton({ jobId, review, barIndices, partIds, basis }: CheckButtonProps) {
  const queryClient = useQueryClient()
  const { scoreVersion } = review
  const selection = { jobId, barIndices, partIds, basis }
  const estimate = useQuery({
    queryKey: [
      ...checkEstimateQueryKey({ jobId, scoreVersion }),
      review,
      estimateKeyOfBasis(basis),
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
        The cost of a check could not be estimated: {estimate.error.message}{' '}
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
        variant={basis.kind === 'sheet' ? 'secondary' : 'primary'}
        disabled={!canStart}
        onClick={() => start.mutate()}
      >
        {describeCheckButton({ estimate: estimate.data, basis })}
      </Button>
      {start.error !== null && <span role="alert">{start.error.message}</span>}
    </>
  )
}

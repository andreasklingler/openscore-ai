import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { type CheckSelection, estimateCheck, startCheck } from '../../api/checks.ts'
import { checkEstimateQueryKey, checksQueryKey } from '../../lib/queryKeys.ts'
import { Button } from '../../components/Button.tsx'
import { describeCheckButton } from './checkText.ts'

type CheckButtonProps = CheckSelection & {
  scoreVersion: number
}

/** Starts the AI on the selected bars, showing the estimated cost first. */
export function CheckButton({ jobId, scoreVersion, barIndices, partIds }: CheckButtonProps) {
  const queryClient = useQueryClient()
  const selection = { jobId, barIndices, partIds }
  const estimate = useQuery({
    queryKey: [...checkEstimateQueryKey({ jobId, scoreVersion }), barIndices, partIds],
    queryFn: () => estimateCheck(selection),
  })
  const start = useMutation({
    mutationFn: () => startCheck(selection),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: checksQueryKey({ jobId, scoreVersion }) }),
  })
  if (estimate.data === undefined) {
    return null
  }
  const canCheck = estimate.data.is_ai_enabled && estimate.data.bar_count > 0
  return (
    <>
      <Button
        variant="primary"
        disabled={!canCheck || start.isPending}
        onClick={() => start.mutate()}
      >
        {describeCheckButton(estimate.data)}
      </Button>
      {start.error !== null && <span role="alert">{start.error.message}</span>}
    </>
  )
}

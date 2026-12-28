import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import type { DecisionKind } from '../../api/apiClient.ts'
import { decideIssue, finishReview, retryPage } from '../../api/review.ts'
import { whenNotesAreSaved } from './noteSaveQueue.ts'
import { jobQueryKey, reviewStateQueryKey } from '../../lib/queryKeys.ts'

type FailedAction = {
  failedAction: string
  error: Error
}

export type DecisionOnIssue = {
  issueId: string
  kind: DecisionKind
  scoreVersion: number
  /** Which offered fix to accept; left out for the suggested one. */
  fixIndex?: number
}

function describeActionError({ failedAction, error }: FailedAction): string {
  return `${failedAction}: ${error.message}`
}

/**
 * The three things the user can do on the review screen: decide an issue, retry a failed page
 * and finish the review. A success puts the backend's answer into the cached job or review; a
 * failure (for example a score that changed meanwhile) fetches both again, so the screen shows
 * what the backend has, and keeps the error to show it.
 */
export function useReviewActions(jobId: string) {
  const queryClient = useQueryClient()
  const [actionError, setActionError] = useState<string | null>(null)

  async function fetchJobAndReviewAgain(): Promise<void> {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: jobQueryKey(jobId) }),
      queryClient.invalidateQueries({ queryKey: reviewStateQueryKey(jobId) }),
    ])
  }

  async function keepErrorAndFetchAgain({ failedAction, error }: FailedAction): Promise<void> {
    setActionError(describeActionError({ failedAction, error }))
    await fetchJobAndReviewAgain()
  }

  const decideMutation = useMutation({
    mutationFn: (decision: DecisionOnIssue) => decideIssue({ jobId, ...decision }),
    onMutate: () => setActionError(null),
    onSuccess: (reviewState) => {
      queryClient.setQueryData(reviewStateQueryKey(jobId), reviewState)
    },
    onError: (error) =>
      keepErrorAndFetchAgain({ failedAction: 'The decision could not be saved', error }),
  })

  const retryMutation = useMutation({
    mutationFn: (pageNumber: number) => retryPage({ jobId, pageNumber }),
    onMutate: () => setActionError(null),
    onSuccess: async (job) => {
      queryClient.setQueryData(jobQueryKey(jobId), job)
      // The review now answers `retrying_page`, which starts polling until the page is read.
      await queryClient.invalidateQueries({ queryKey: reviewStateQueryKey(jobId) })
    },
    onError: (error) =>
      keepErrorAndFetchAgain({ failedAction: 'The page could not be read again', error }),
  })

  const finishMutation = useMutation({
    mutationFn: async () => {
      await whenNotesAreSaved()
      return finishReview(jobId)
    },
    onMutate: () => setActionError(null),
    onSuccess: (job) => {
      queryClient.setQueryData(jobQueryKey(jobId), job)
    },
    onError: (error) =>
      keepErrorAndFetchAgain({ failedAction: 'The review could not be finished', error }),
  })

  return {
    decideIssue: decideMutation.mutate,
    retryPage: retryMutation.mutate,
    finishReview: finishMutation.mutate,
    isPending: decideMutation.isPending || retryMutation.isPending || finishMutation.isPending,
    actionError,
  }
}

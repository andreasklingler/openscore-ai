import { useMutation, useQueryClient } from '@tanstack/react-query'

import { acceptProposals, type Proposal, rejectProposals } from './checksApi.ts'
import type { ScoreVersionOfJob } from '../../api/review.ts'
import { Button } from '../../components/Button.tsx'
import { jobQueryKey } from '../../lib/queryKeys.ts'
import { describeBar, describeNotes } from '../history/historyText.ts'
import { describeCertainty } from './checkText.ts'
import styles from './ProposalList.module.css'
import { useChecks } from './useChecks.ts'

type ProposalListProps = ScoreVersionOfJob & {
  /** Whether the score can be changed now. */
  canChange: boolean
  /** Waits until the user's unsaved notes are saved. */
  prepareChange: () => Promise<number>
}

/** What the last checks propose, each with before and after. Nothing changes until accepted. */
export function ProposalList({ jobId, scoreVersion, canChange, prepareChange }: ProposalListProps) {
  const queryClient = useQueryClient()
  const checks = useChecks({ jobId, scoreVersion })
  const proposals = checks.data?.proposals ?? []
  const answer = useMutation({
    mutationFn: (send: () => Promise<void>) => send(),
    onSettled: () => queryClient.invalidateQueries({ queryKey: jobQueryKey(jobId) }),
  })

  function accept(proposalIds: number[]): void {
    answer.mutate(async () => {
      // So that a proposal never overtakes a note the user is still saving.
      await prepareChange()
      await acceptProposals({ jobId, proposalIds })
    })
  }

  function reject(proposalIds: number[]): void {
    answer.mutate(() => rejectProposals({ jobId, proposalIds }))
  }

  if (checks.isError) {
    return (
      <p>
        The proposals could not be loaded.{' '}
        <button type="button" onClick={() => void checks.refetch()}>
          Retry
        </button>
      </p>
    )
  }
  if (proposals.length === 0) {
    return null
  }
  const isDisabled = !canChange || answer.isPending
  return (
    <section className={styles.proposals} aria-label="Proposals">
      <div className={styles.heading}>
        <strong>Proposals ({proposals.length})</strong>
        <Button
          variant="secondary"
          disabled={isDisabled}
          onClick={() => accept(proposals.map((each) => each.proposal_id))}
        >
          Accept all
        </Button>
      </div>
      {answer.error !== null && <p role="alert">{answer.error.message}</p>}
      <ol className={styles.entries}>
        {proposals.map((proposal) => (
          <ProposalItem
            key={proposal.proposal_id}
            proposal={proposal}
            isDisabled={isDisabled}
            onAccept={() => accept([proposal.proposal_id])}
            onReject={() => reject([proposal.proposal_id])}
          />
        ))}
      </ol>
    </section>
  )
}

type ProposalItemProps = {
  proposal: Proposal
  isDisabled: boolean
  onAccept: () => void
  onReject: () => void
}

function ProposalItem({ proposal, isDisabled, onAccept, onReject }: ProposalItemProps) {
  const bar = describeBar(proposal.change)
  return (
    <li className={styles.entry}>
      <strong>{bar}</strong>
      <span>{describeCertainty(proposal.certainty)}</span>
      <span>Before: {describeNotes(proposal.change.before)}</span>
      <span>After: {describeNotes(proposal.change.after)}</span>
      <div className={styles.answers}>
        <Button
          variant="primary"
          aria-label={`Accept ${bar}`}
          disabled={isDisabled}
          onClick={onAccept}
        >
          Accept
        </Button>
        <Button
          variant="secondary"
          aria-label={`Reject ${bar}`}
          disabled={isDisabled}
          onClick={onReject}
        >
          Reject
        </Button>
      </div>
    </li>
  )
}

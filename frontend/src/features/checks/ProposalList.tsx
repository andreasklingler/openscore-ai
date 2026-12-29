import { useMutation, useQueryClient } from '@tanstack/react-query'

import { acceptProposals, type Proposal, rejectProposals } from '../../api/checks.ts'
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
  const proposals = useChecks({ jobId, scoreVersion }).data?.proposals ?? []
  const answer = useMutation({
    mutationFn: async ({ isAccepted, ids }: { isAccepted: boolean; ids: number[] }) => {
      // So that a proposal never overtakes a note the user is still saving.
      await prepareChange()
      const send = isAccepted ? acceptProposals : rejectProposals
      await send({ jobId, proposalIds: ids })
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: jobQueryKey(jobId) }),
  })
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
          onClick={() =>
            answer.mutate({ isAccepted: true, ids: proposals.map((each) => each.proposal_id) })
          }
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
            onAnswer={(isAccepted) => answer.mutate({ isAccepted, ids: [proposal.proposal_id] })}
          />
        ))}
      </ol>
    </section>
  )
}

type ProposalItemProps = {
  proposal: Proposal
  isDisabled: boolean
  onAnswer: (isAccepted: boolean) => void
}

function ProposalItem({ proposal, isDisabled, onAnswer }: ProposalItemProps) {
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
          onClick={() => onAnswer(true)}
        >
          Accept
        </Button>
        <Button
          variant="secondary"
          aria-label={`Reject ${bar}`}
          disabled={isDisabled}
          onClick={() => onAnswer(false)}
        >
          Reject
        </Button>
      </div>
    </li>
  )
}

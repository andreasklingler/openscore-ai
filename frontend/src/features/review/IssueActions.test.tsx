import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { IssueActions } from './IssueActions.tsx'

describe('IssueActions', () => {
  it('offers one button per other fix and reports its number', async () => {
    const onAcceptOtherFix = vi.fn()
    const issue = sampleIssue({
      level: 'measure',
      other_fix_descriptions: ['Add a quarter rest at the end', 'Change to D4 half'],
    })
    render(
      <IssueActions
        issue={issue}
        isDisabled={false}
        onAccept={vi.fn()}
        onAcceptOtherFix={onAcceptOtherFix}
        onKeep={vi.fn()}
        onRetryPage={vi.fn()}
      />,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Instead: Change to D4 half' }))

    expect(onAcceptOtherFix).toHaveBeenCalledExactlyOnceWith(2)
  })

  it('offers no Accept for a corrected bar, only the other readings', async () => {
    const onAccept = vi.fn()
    const issue = sampleIssue({
      level: 'measure',
      is_pre_corrected: true,
      fix_description: 'Change to D4 half',
      other_fix_descriptions: ['Restore what was read'],
    })
    render(
      <IssueActions
        issue={issue}
        isDisabled={false}
        onAccept={onAccept}
        onAcceptOtherFix={vi.fn()}
        onKeep={vi.fn()}
        onRetryPage={vi.fn()}
      />,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Instead: Change to D4 half' }))

    expect(screen.queryByRole('button', { name: 'Accept' })).not.toBeInTheDocument()
    expect(onAccept).toHaveBeenCalledOnce()
  })

  it('calls the fix that takes a correction back Undo', async () => {
    const onAcceptOtherFix = vi.fn()
    const issue = sampleIssue({
      level: 'measure',
      is_pre_corrected: true,
      fix_description: 'Change to D4 half',
      other_fix_descriptions: ['Restore what was read'],
      undo_fix_index: 1,
    })
    render(
      <IssueActions
        issue={issue}
        isDisabled={false}
        onAccept={vi.fn()}
        onAcceptOtherFix={onAcceptOtherFix}
        onKeep={vi.fn()}
        onRetryPage={vi.fn()}
      />,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Undo' }))

    expect(onAcceptOtherFix).toHaveBeenCalledExactlyOnceWith(1)
  })
})

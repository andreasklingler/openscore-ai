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
})

import { render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { IssuePanel } from './IssuePanel.tsx'

describe('IssuePanel', () => {
  it('lists what the app handled apart, and counts only the cases', () => {
    const openCase = sampleIssue({ issue_id: 'case', message: 'Check this note.' })
    const handled = sampleIssue({
      issue_id: 'handled',
      message: 'The bar was filled.',
      is_handled_automatically: true,
    })

    render(
      <IssuePanel
        openIssues={[openCase, handled]}
        openIssueCount={1}
        partNames={[]}
        chosenPartName={null}
        onChoosePart={vi.fn()}
        selectedIssue={openCase}
        onSelectIssue={vi.fn()}
      />,
    )

    expect(screen.getByRole('heading', { name: '1 open issue' })).toBeInTheDocument()
    expect(screen.getByText('Handled automatically (1)')).toBeInTheDocument()
    const openList = screen.getByRole('list', { name: 'Open issues' })
    expect(within(openList).queryByText('The bar was filled.')).not.toBeInTheDocument()
  })
})

import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { IssuePanel } from './IssuePanel.tsx'

const ALTO = sampleIssue({ issue_id: 'alto', part_name: 'Alto' })

function renderPanel({ partNames }: { partNames: readonly string[] }) {
  const onChoosePart = vi.fn()
  render(
    <IssuePanel
      openIssues={[ALTO]}
      openIssueCount={3}
      partNames={partNames}
      chosenPartName={null}
      onChoosePart={onChoosePart}
      selectedIssue={ALTO}
      onSelectIssue={vi.fn()}
    />,
  )
  return onChoosePart
}

describe('IssuePanel part filter', () => {
  it('reports the chosen part, and all parts as null', () => {
    const onChoosePart = renderPanel({ partNames: ['Soprano', 'Alto'] })
    const select = screen.getByRole('combobox', { name: 'Part' })

    fireEvent.change(select, { target: { value: 'Alto' } })
    fireEvent.change(select, { target: { value: '' } })

    expect(onChoosePart.mock.calls).toEqual([['Alto'], [null]])
    expect(screen.getByText('1 of 3 open issues')).toBeDefined()
  })

  it('offers no filter with issues of one part only', () => {
    renderPanel({ partNames: ['Alto'] })

    expect(screen.queryByRole('combobox')).toBeNull()
  })
})

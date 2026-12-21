import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { ProgressBar } from './ProgressBar.tsx'

describe('ProgressBar', () => {
  it('is hidden from screen readers, because a text next to it carries the meaning', () => {
    const { container } = render(<ProgressBar doneCount={1} totalCount={3} />)

    expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'true')
  })

  it('fills the share of done items', () => {
    const { container } = render(<ProgressBar doneCount={1} totalCount={4} />)

    const fill = container.firstElementChild?.firstElementChild
    expect(fill).toHaveStyle({ width: '25%' })
  })
})

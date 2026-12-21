import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { AppHeader } from './AppHeader.tsx'

describe('AppHeader', () => {
  it('shows the wordmark as plain text on the start page', () => {
    render(<AppHeader isWordmarkLink={false} />)

    expect(screen.getByRole('banner')).toHaveTextContent('OpenScore AI')
    expect(screen.queryByRole('link')).toBeNull()
  })

  it('links the wordmark to the start page on other screens', () => {
    render(<AppHeader isWordmarkLink />)

    expect(screen.getByRole('link', { name: 'OpenScore AI' })).toHaveAttribute('href', '/')
  })

  it("shows the screen's own content after the wordmark", () => {
    render(
      <AppHeader isWordmarkLink>
        <a href="/">Back to uploads</a>
      </AppHeader>,
    )

    const header = screen.getByRole('banner')
    expect(header).toHaveTextContent(/^OpenScore AI.*Back to uploads$/)
  })
})

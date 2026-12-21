import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { BackendStatusIndicator } from './BackendStatusIndicator.tsx'

describe('BackendStatusIndicator', () => {
  it.each(['checking', 'ok', 'unreachable'] as const)(
    'names the %s status in words',
    (backendStatus) => {
      const { container } = render(<BackendStatusIndicator backendStatus={backendStatus} />)

      expect(container).toHaveTextContent(`Backend status: ${backendStatus}`)
      expect(screen.getByText(backendStatus)).toBeInTheDocument()
    },
  )
})

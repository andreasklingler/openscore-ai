import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { sampleJob } from '../../testing/sampleJobs.ts'
import { JobDetails } from './JobDetails.tsx'

describe('JobDetails of a job waiting to be checked', () => {
  it('links to the confirm step until it is confirmed', () => {
    render(<JobDetails job={sampleJob({ id: 'job-1', state: 'awaiting_choice' })} />)

    expect(screen.getByRole('link', { name: 'Check parts' })).toHaveAttribute(
      'href',
      '/jobs/job-1/check',
    )
  })

  it('offers no link once confirmed', () => {
    const job = sampleJob({ state: 'awaiting_choice', has_reading_choice: true })

    render(<JobDetails job={job} />)

    expect(screen.queryByRole('link', { name: 'Check parts' })).not.toBeInTheDocument()
  })
})

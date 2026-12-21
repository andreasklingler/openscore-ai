import { describe, expect, it } from 'vitest'

import { jobIdFromReviewPath, reviewPathOfJob } from './reviewPath.ts'

const JOB_ID = '7d1f3c52-2b8e-4a39-9f43-6c1e0b5f2a10'

describe('reviewPathOfJob', () => {
  it('builds the review address of the job', () => {
    expect(reviewPathOfJob(JOB_ID)).toBe(`/jobs/${JOB_ID}/review`)
  })
})

describe('jobIdFromReviewPath', () => {
  it('reads the job id back from the review address', () => {
    expect(jobIdFromReviewPath(reviewPathOfJob(JOB_ID))).toBe(JOB_ID)
  })

  it('accepts a trailing slash', () => {
    expect(jobIdFromReviewPath(`/jobs/${JOB_ID}/review/`)).toBe(JOB_ID)
  })

  it.each(['/', '/jobs', `/jobs/${JOB_ID}`, `/jobs/${JOB_ID}/review/extra`])(
    'returns null for %s',
    (pathname) => {
      expect(jobIdFromReviewPath(pathname)).toBeNull()
    },
  )
})

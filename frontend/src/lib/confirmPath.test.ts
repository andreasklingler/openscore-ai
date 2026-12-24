import { describe, expect, it } from 'vitest'

import { confirmPathOfJob, jobIdFromConfirmPath } from './confirmPath.ts'

describe('confirm path', () => {
  it('names the job and reads it back', () => {
    expect(jobIdFromConfirmPath(confirmPathOfJob('a b'))).toBe('a b')
    expect(jobIdFromConfirmPath('/jobs/a/review')).toBeNull()
  })
})

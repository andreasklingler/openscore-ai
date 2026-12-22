import { describe, expect, it } from 'vitest'

import { exportFileUrl } from './export.ts'

describe('exportFileUrl', () => {
  it.each([
    ['musicxml', '/api/v1/jobs/job-1/export/musicxml'],
    ['midi', '/api/v1/jobs/job-1/export/midi'],
    ['pdf', '/api/v1/jobs/job-1/export/pdf'],
  ] as const)('points a %s download at the export route', (exportFormat, expectedUrl) => {
    expect(exportFileUrl({ jobId: 'job-1', exportFormat })).toBe(expectedUrl)
  })

  it('encodes the job id', () => {
    expect(exportFileUrl({ jobId: 'a/b', exportFormat: 'midi' })).toBe(
      '/api/v1/jobs/a%2Fb/export/midi',
    )
  })
})

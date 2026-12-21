import { describe, expect, it } from 'vitest'

import { stubFetchByPath } from '../testing/fakeFetch.ts'
import { sampleReviewState } from '../testing/sampleReview.ts'
import { ApiRequestError } from './apiRequestError.ts'
import { fetchReviewState, fetchScoreMusicXml, pageImageUrl } from './review.ts'

const JOB_ID = '7d1f3c52-2b8e-4a39-9f43-6c1e0b5f2a10'
const JOB_STATE_CONFLICT_BODY = {
  error: { code: 'job_state_conflict', message: 'The job is not ready for review.' },
}

describe('fetchReviewState', () => {
  it('returns the review state of the job', async () => {
    const reviewState = sampleReviewState()
    stubFetchByPath({ [`/api/v1/jobs/${JOB_ID}/review`]: { status: 200, body: reviewState } })

    const fetchedReviewState = await fetchReviewState(JOB_ID)

    expect(fetchedReviewState).toEqual(reviewState)
  })

  it('throws the backend error when the job is not in review', async () => {
    stubFetchByPath({
      [`/api/v1/jobs/${JOB_ID}/review`]: { status: 409, body: JOB_STATE_CONFLICT_BODY },
    })

    await expect(fetchReviewState(JOB_ID)).rejects.toThrow(
      new ApiRequestError({
        code: 'job_state_conflict',
        message: 'The job is not ready for review.',
      }),
    )
  })
})

describe('fetchScoreMusicXml', () => {
  it('returns the MusicXML of the requested score version as text', async () => {
    stubFetchByPath({
      [`/api/v1/jobs/${JOB_ID}/score.musicxml?version=3`]: {
        status: 200,
        text: '<score-partwise/>',
      },
    })

    const musicXml = await fetchScoreMusicXml({ jobId: JOB_ID, scoreVersion: 3 })

    expect(musicXml).toBe('<score-partwise/>')
  })

  it('throws the backend error for a version the job does not have', async () => {
    stubFetchByPath({
      [`/api/v1/jobs/${JOB_ID}/score.musicxml?version=9`]: {
        status: 404,
        body: { error: { code: 'not_found', message: 'No such score version.' } },
      },
    })

    await expect(fetchScoreMusicXml({ jobId: JOB_ID, scoreVersion: 9 })).rejects.toThrow(
      new ApiRequestError({ code: 'not_found', message: 'No such score version.' }),
    )
  })
})

describe('pageImageUrl', () => {
  it('points to the image route of the page', () => {
    expect(pageImageUrl({ jobId: JOB_ID, pageNumber: 2 })).toBe(
      `/api/v1/jobs/${JOB_ID}/pages/2/image`,
    )
  })
})

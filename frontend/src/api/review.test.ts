import { describe, expect, it } from 'vitest'

import { stubFetchByPath } from '../testing/fakeFetch.ts'
import { sampleJob } from '../testing/sampleJobs.ts'
import { sampleReviewState } from '../testing/sampleReview.ts'
import { ApiRequestError } from './apiRequestError.ts'
import {
  decideIssue,
  fetchReviewState,
  fetchScoreMusicXml,
  finishReview,
  pageImageUrl,
  retryPage,
} from './review.ts'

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

function onlyRequestOf(fakeFetch: ReturnType<typeof stubFetchByPath>['fakeFetch']): Request {
  const [firstCall] = fakeFetch.mock.calls
  if (firstCall === undefined) {
    throw new Error('No request was sent')
  }
  return firstCall[0]
}

describe('decideIssue', () => {
  it('posts the decision with the seen score version and returns the new review', async () => {
    const reviewStateAfterDecision = sampleReviewState({ score_version: 4, open_issues: [] })
    const { fakeFetch } = stubFetchByPath({
      [`/api/v1/jobs/${JOB_ID}/decisions`]: { status: 200, body: reviewStateAfterDecision },
    })

    const reviewState = await decideIssue({
      jobId: JOB_ID,
      issueId: 'issue-1',
      kind: 'accept',
      scoreVersion: 3,
    })

    expect(reviewState).toEqual(reviewStateAfterDecision)
    const request = onlyRequestOf(fakeFetch)
    expect(request.method).toBe('POST')
    expect(await request.json()).toEqual({ issue_id: 'issue-1', kind: 'accept', score_version: 3 })
  })

  it('throws the backend error when the score version is outdated', async () => {
    stubFetchByPath({
      [`/api/v1/jobs/${JOB_ID}/decisions`]: {
        status: 409,
        body: { error: { code: 'score_version_conflict', message: 'The score has changed.' } },
      },
    })

    await expect(
      decideIssue({ jobId: JOB_ID, issueId: 'issue-1', kind: 'keep', scoreVersion: 1 }),
    ).rejects.toThrow(
      new ApiRequestError({ code: 'score_version_conflict', message: 'The score has changed.' }),
    )
  })
})

describe('retryPage', () => {
  it('posts to the retry route of the page and returns the job', async () => {
    const retryingJob = sampleJob({ id: JOB_ID, state: 'retrying_page' })
    const { fakeFetch } = stubFetchByPath({
      [`/api/v1/jobs/${JOB_ID}/pages/2/retry`]: { status: 202, body: retryingJob },
    })

    const job = await retryPage({ jobId: JOB_ID, pageNumber: 2 })

    expect(job).toEqual(retryingJob)
    expect(onlyRequestOf(fakeFetch).method).toBe('POST')
  })

  it('throws the backend error for a page that is not failed', async () => {
    stubFetchByPath({
      [`/api/v1/jobs/${JOB_ID}/pages/1/retry`]: {
        status: 409,
        body: { error: { code: 'page_not_failed', message: 'Page 1 was read.' } },
      },
    })

    await expect(retryPage({ jobId: JOB_ID, pageNumber: 1 })).rejects.toThrow(
      new ApiRequestError({ code: 'page_not_failed', message: 'Page 1 was read.' }),
    )
  })
})

describe('finishReview', () => {
  it('posts to the finish route and returns the reviewed job', async () => {
    const reviewedJob = sampleJob({ id: JOB_ID, state: 'reviewed' })
    const { fakeFetch } = stubFetchByPath({
      [`/api/v1/jobs/${JOB_ID}/review/finish`]: { status: 200, body: reviewedJob },
    })

    const job = await finishReview(JOB_ID)

    expect(job).toEqual(reviewedJob)
    expect(onlyRequestOf(fakeFetch).method).toBe('POST')
  })

  it('throws the backend error while a page is being read again', async () => {
    stubFetchByPath({
      [`/api/v1/jobs/${JOB_ID}/review/finish`]: { status: 409, body: JOB_STATE_CONFLICT_BODY },
    })

    await expect(finishReview(JOB_ID)).rejects.toThrow(
      new ApiRequestError({
        code: 'job_state_conflict',
        message: 'The job is not ready for review.',
      }),
    )
  })
})

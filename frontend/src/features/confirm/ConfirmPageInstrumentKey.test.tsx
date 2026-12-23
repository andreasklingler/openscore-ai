import { screen, waitFor } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob } from '../../testing/sampleJobs.ts'
import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { ConfirmPage } from './ConfirmPage.tsx'

const JOB_PATH = '/api/v1/jobs/job-1'
const SURVEY = {
  page_number: 1,
  title: null,
  composer: null,
  date_text: null,
  has_lyrics: false,
  lyrics_language: null,
  staves: [
    {
      staff_number: 1,
      printed_label: 'Horn in F',
      performers: [
        { performer_kind: 'instrument', voice_type: null, instrument: 'horn', instrument_key: 'f' },
      ],
      confidence: 0.9,
      is_joined_to_staff_above: false,
    },
  ],
}

function renderConfirmPage() {
  const waitingJob = sampleJob({ id: 'job-1', state: 'awaiting_choice' })
  const { fakeFetch } = stubFetchByPath({
    [JOB_PATH]: { status: 200, body: waitingJob },
    [`${JOB_PATH}/survey`]: { status: 200, body: SURVEY },
    [`${JOB_PATH}/reading-choice`]: { status: 200, body: waitingJob },
  })
  renderWithQueryClient(<ConfirmPage jobId="job-1" />)
  return fakeFetch
}

async function sentChoice(fakeFetch: ReturnType<typeof renderConfirmPage>): Promise<unknown> {
  const post = fakeFetch.mock.calls
    .map(([request]) => request)
    .find((request) => request.method === 'POST')
  return post?.json()
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('ConfirmPage with a transposing instrument', () => {
  it.each([
    { selected: 'e_flat', sent: 'e_flat' },
    { selected: '', sent: null },
  ])('sends the chosen key "$selected"', async ({ selected, sent }) => {
    vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    const fakeFetch = renderConfirmPage()
    const user = userEvent.setup()

    const key = await screen.findByLabelText('Part instrument key')
    expect(key).toHaveValue('f')
    await user.selectOptions(key, selected)
    await user.click(screen.getByRole('button', { name: 'Start reading' }))

    await waitFor(async () => {
      expect(await sentChoice(fakeFetch)).toMatchObject({
        staves: [{ performers: [{ instrument: 'horn', instrument_key: sent }] }],
      })
    })
  })

  it('asks for no key where the instrument has none, and forgets the old one', async () => {
    vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    const fakeFetch = renderConfirmPage()
    const user = userEvent.setup()

    await user.selectOptions(
      await screen.findByLabelText('Part voice or instrument'),
      'instrument:violin',
    )
    expect(screen.queryByLabelText('Part instrument key')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Start reading' }))

    await waitFor(async () => {
      expect(await sentChoice(fakeFetch)).toMatchObject({
        staves: [{ performers: [{ instrument: 'violin', instrument_key: null }] }],
      })
    })
  })
})

describe('ConfirmPage with two players of one instrument', () => {
  it('starts them as one part', async () => {
    const horn = { performer_kind: 'instrument', voice_type: null, instrument: 'horn' }
    const staff = { ...SURVEY.staves[0], performers: [horn, horn] }
    stubFetchByPath({
      [JOB_PATH]: { status: 200, body: sampleJob({ id: 'job-1', state: 'awaiting_choice' }) },
      [`${JOB_PATH}/survey`]: { status: 200, body: { ...SURVEY, staves: [staff] } },
    })

    renderWithQueryClient(<ConfirmPage jobId="job-1" />)

    expect(await screen.findByLabelText('Keep both in one part')).toBeChecked()
  })
})

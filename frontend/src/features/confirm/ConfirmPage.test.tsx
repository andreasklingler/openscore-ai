import { screen, waitFor, within } from '@testing-library/react'
import { userEvent } from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { SurveyResponse } from '../../api/readingChoice.ts'
import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { sampleJob } from '../../testing/sampleJobs.ts'
import { confirmPathOfJob, jobIdFromConfirmPath } from '../../lib/confirmPath.ts'
import { ConfirmPage } from './ConfirmPage.tsx'

const JOB_PATH = '/api/v1/jobs/job-1'

const SURVEY: SurveyResponse = {
  page_number: 2,
  title: 'Abendlied',
  composer: null,
  date_text: null,
  has_lyrics: true,
  lyrics_language: 'german',
  staves: [
    {
      staff_number: 1,
      printed_label: 'S.A.',
      performers: [
        { performer_kind: 'voice', voice_type: 'soprano', instrument: null },
        { performer_kind: 'voice', voice_type: 'alto', instrument: null },
      ],
      confidence: 0.9,
      is_joined_to_staff_above: false,
    },
    {
      staff_number: 2,
      printed_label: null,
      performers: [{ performer_kind: 'unknown', voice_type: null, instrument: null }],
      confidence: 0.2,
      is_joined_to_staff_above: false,
    },
  ],
}

function renderConfirmPage(survey: unknown = SURVEY) {
  const waitingJob = sampleJob({ id: 'job-1', state: 'awaiting_choice' })
  const { fakeFetch } = stubFetchByPath({
    [JOB_PATH]: { status: 200, body: waitingJob },
    [`${JOB_PATH}/survey`]: { status: 200, body: survey },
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

describe('ConfirmPage', () => {
  it('sends the corrected answers and returns to the uploads', async () => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    const fakeFetch = renderConfirmPage()
    const user = userEvent.setup()

    const composer = await screen.findByLabelText('Composer')
    await user.type(composer, 'Rheinberger')
    await user.click(screen.getByLabelText('Keep both in one part'))
    await user.selectOptions(screen.getByLabelText('Part voice or instrument'), 'instrument:organ')
    await user.click(screen.getByRole('button', { name: 'Start reading' }))

    await waitFor(() => {
      expect(assign).toHaveBeenCalledWith('/')
    })
    expect(await sentChoice(fakeFetch)).toMatchObject({
      title: 'Abendlied',
      composer: 'Rheinberger',
      lyrics_language: 'german',
      staves: [
        { staff_number: 1, sharing: 'joint', performers: [{ name: 'Soprano' }, { name: 'Alto' }] },
        { staff_number: 2, performers: [{ name: 'Organ', instrument: 'organ' }] },
      ],
    })
  })

  it('needs a name for every part and at least one staff', async () => {
    renderConfirmPage()
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Split into two' }))

    expect(screen.getByRole('button', { name: 'Start reading' })).toBeDisabled()
    expect(screen.getByText('Every part needs a name.')).toBeInTheDocument()
    for (const skip of screen.getAllByLabelText('Leave this staff out')) {
      await user.click(skip)
    }
    expect(screen.getByText('Keep at least one staff.')).toBeInTheDocument()
  })

  it('can drop the second voice and change the lyrics language', async () => {
    renderConfirmPage()
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Remove lower voice' }))
    await user.selectOptions(screen.getByLabelText('Language of the lyrics'), 'latin')

    expect(screen.getAllByLabelText('Part name')).toHaveLength(2)
    expect(screen.getByLabelText('Language of the lyrics')).toHaveValue('latin')
  })

  it('shows the surveyed page', async () => {
    renderConfirmPage()

    expect(await screen.findByAltText('Page 2 of the uploaded sheet')).toBeInTheDocument()
  })

  it('keeps a typed name and numbers two parts chosen alike', async () => {
    vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    const fakeFetch = renderConfirmPage()
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Remove lower voice' }))
    const [firstName, secondName] = screen.getAllByLabelText('Part name')
    const [firstKind, secondKind] = screen.getAllByLabelText('Part voice or instrument')
    if (!firstName || !secondName || !firstKind || !secondKind) {
      throw new Error('Two staves were expected')
    }
    await user.selectOptions(firstKind, 'instrument:horn')
    await user.selectOptions(secondKind, 'instrument:horn')
    await user.click(screen.getByRole('button', { name: 'Start reading' }))

    await waitFor(async () => {
      expect(await sentChoice(fakeFetch)).toMatchObject({
        staves: [{ performers: [{ name: 'Horn 1' }] }, { performers: [{ name: 'Horn 2' }] }],
      })
    })
    await user.clear(firstName)
    await user.type(firstName, 'Horn in F')
    await user.selectOptions(firstKind, 'instrument:trumpet')
    expect(firstName).toHaveValue('Horn in F')
    expect(secondName).toHaveValue('Horn')
  })

  it('says when the sheet is not waiting', async () => {
    stubFetchByPath({
      [JOB_PATH]: { status: 200, body: sampleJob({ id: 'job-1', state: 'reviewed' }) },
      [`${JOB_PATH}/survey`]: { status: 200, body: SURVEY },
    })

    renderWithQueryClient(<ConfirmPage jobId="job-1" />)

    expect(await screen.findByText('This sheet is not waiting to be checked.')).toBeInTheDocument()
  })
})

describe('confirm path', () => {
  it('names the job and reads it back', () => {
    expect(jobIdFromConfirmPath(confirmPathOfJob('a b'))).toBe('a b')
    expect(jobIdFromConfirmPath('/jobs/a/review')).toBeNull()
  })

  it('sends two staves of one instrument as joined', async () => {
    vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    const fakeFetch = renderConfirmPage()
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Remove lower voice' }))
    await user.click(screen.getByLabelText('Same instrument as the staff above (piano, organ)'))
    await user.click(screen.getByRole('button', { name: 'Start reading' }))

    await waitFor(async () => {
      expect(await sentChoice(fakeFetch)).toMatchObject({
        staves: [{ is_joined_to_staff_above: false }, { is_joined_to_staff_above: true }],
      })
    })
  })

  it('numbers the default names anew when staves are joined', async () => {
    const piano = { voice_type: null, instrument: 'piano' }
    const hand = {
      printed_label: null,
      performers: [piano, piano],
      is_joined_to_staff_above: false,
    }
    const staves = [
      { ...hand, staff_number: 1 },
      { ...hand, staff_number: 2 },
    ]
    renderConfirmPage({ ...SURVEY, staves })
    const user = userEvent.setup()

    await user.click(
      await screen.findByLabelText('Same instrument as the staff above (piano, organ)'),
    )

    expect(screen.queryByDisplayValue('Piano 1')).not.toBeInTheDocument()
  })

  it('keeps a typed name when another staff is left out', async () => {
    renderConfirmPage()
    const user = userEvent.setup()

    const name = await screen.findByLabelText('Part name')
    await user.clear(name)
    await user.type(name, 'Organ 2')
    const firstStaff = within(screen.getByRole('group', { name: /Staff 1/ }))
    await user.click(firstStaff.getByLabelText('Leave this staff out'))

    expect(screen.getByLabelText('Part name')).toHaveValue('Organ 2')
  })

  it('does not join a staff to one with two parts', async () => {
    renderConfirmPage()
    const user = userEvent.setup()

    await user.click(
      await screen.findByLabelText('Same instrument as the staff above (piano, organ)'),
    )

    expect(
      screen.getByText('A staff with two parts cannot be one instrument with another staff.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start reading' })).toBeDisabled()
  })
})

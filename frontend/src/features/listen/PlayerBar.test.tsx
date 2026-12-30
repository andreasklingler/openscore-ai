import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { describe, expect, it } from 'vitest'

import { stubAudioContext } from '../../testing/fakeAudio.ts'
import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { sampleJob } from '../../testing/sampleJobs.ts'
import { sampleReviewState } from '../../testing/sampleReview.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { PlayerBar } from './PlayerBar.tsx'

const JOB = sampleJob({ id: 'job-1', state: 'ready_for_review' })
const PLAYER_BAR = <PlayerBar job={JOB} reviewState={sampleReviewState({})} />

const PLAYBACK = {
  quarter_notes_per_minute: 60,
  measures: [{ measure_index: 0, start: 0, length: 4 }],
  lines: [
    {
      part_id: 'P1',
      part_name: 'Soprano',
      voice_number: 1,
      notes: [{ element_ids: ['a'], start: 0, length: 4, midi_pitch: 69, velocity: 80 }],
    },
  ],
}

async function renderLoadedPlayerBar() {
  const audio = stubAudioContext()
  stubFetchByPath({ '/api/v1/jobs/job-1/playback': { status: 200, body: PLAYBACK } })
  // A wrapper, so that a later render keeps the loaded queries.
  const queryClient = new QueryClient()
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const { rerender } = render(PLAYER_BAR, { wrapper })
  await waitFor(() => expect(screen.getByRole('button', { name: 'Play' })).toBeEnabled())
  return { audio, rerender }
}

describe('PlayerBar', () => {
  it('plays and stops with the button', async () => {
    const { audio } = await renderLoadedPlayerBar()

    await userEvent.click(screen.getByRole('button', { name: 'Play' }))
    expect(audio.tones).toEqual([{ frequencyHertz: 440, startSeconds: 0, endSeconds: 4 }])

    await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
    expect(audio.closedContextCount).toBe(1)
    expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()
  })

  it('plays and stops with Space', async () => {
    const { audio } = await renderLoadedPlayerBar()

    await userEvent.keyboard(' ')
    expect(screen.getByRole('button', { name: 'Stop' })).toBeInTheDocument()

    await userEvent.keyboard(' ')
    expect(audio.closedContextCount).toBe(1)
  })

  it('goes on at a new speed from the place reached', async () => {
    const { audio } = await renderLoadedPlayerBar()
    await userEvent.click(screen.getByRole('button', { name: 'Play' }))
    act(() => audio.advanceSeconds(1))

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Speed' }), '50')

    // Three of four quarter notes are left, at half of 60 a minute, from the second 1.
    expect(audio.tones.at(-1)).toEqual({ frequencyHertz: 440, startSeconds: 1, endSeconds: 7 })
  })

  it('offers to play again after the end', async () => {
    const { audio } = await renderLoadedPlayerBar()
    await userEvent.click(screen.getByRole('button', { name: 'Play' }))

    act(() => audio.endTones())

    expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()
  })

  it('stays playable while the sound of a changed score loads', async () => {
    const { rerender } = await renderLoadedPlayerBar()
    const changedScore = sampleReviewState({ score_version: 2 })

    rerender(<PlayerBar job={JOB} reviewState={changedScore} />)

    expect(screen.getByRole('button', { name: 'Play' })).toBeEnabled()
  })

  it('says when the sound cannot be loaded', async () => {
    stubFetchByPath({
      '/api/v1/jobs/job-1/playback': { status: 409, body: { detail: 'not ready' } },
    })

    renderWithQueryClient(PLAYER_BAR)

    expect(await screen.findByText('The sound could not be loaded.')).toBeInTheDocument()
  })
})

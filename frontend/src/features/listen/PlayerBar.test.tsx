import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { type ReactNode, useContext } from 'react'
import { describe, expect, it } from 'vitest'

import type { ReviewStateResponse } from '../../api/apiClient.ts'
import { ListeningContext } from '../../listening/listeningContext.ts'
import { stubAudioContext } from '../../testing/fakeAudio.ts'
import { stubFetchByPath } from '../../testing/fakeFetch.ts'
import { sampleJob } from '../../testing/sampleJobs.ts'
import { sampleReviewState } from '../../testing/sampleReview.ts'
import { renderWithQueryClient } from '../../testing/renderWithQueryClient.tsx'
import { ListeningProvider } from './ListeningProvider.tsx'
import { PlayerBar } from './PlayerBar.tsx'

const JOB = sampleJob({ id: 'job-1', state: 'ready_for_review' })
/** Two bars of one note each, the second an octave above unless said otherwise. */
function playbackWithSecondPitch(secondPitch: number) {
  const first = { element_ids: ['a'], start: 0, length: 4, midi_pitch: 69, velocity: 80 }
  const second = { element_ids: ['b'], start: 4, length: 4, midi_pitch: secondPitch, velocity: 80 }
  return {
    quarter_notes_per_minute: 60,
    measure_element_ids: [['a'], ['b']],
    measures: [
      { measure_index: 0, start: 0, length: 4 },
      { measure_index: 1, start: 4, length: 4 },
    ],
    lines: [{ part_id: 'P1', part_name: 'Soprano', voice_number: 1, notes: [first, second] }],
  }
}

const PLAYBACK = playbackWithSecondPitch(81)

/** Stands in for the drawn score and the note box. */
function ScoreStandIn() {
  const { soundingElementIds, selectNote, playBarOf } = useContext(ListeningContext)
  return (
    <>
      <output data-testid="sounding">{soundingElementIds.join(' ')}</output>
      <button type="button" data-keeps-note-box onClick={() => selectNote('b')}>
        Select the second note
      </button>
      <button type="button" onClick={() => playBarOf('b')}>
        Play the bar of the second note
      </button>
    </>
  )
}

function playerBarOf(reviewState: ReviewStateResponse) {
  return (
    <ListeningProvider job={JOB} reviewState={reviewState}>
      <ScoreStandIn />
      <PlayerBar />
    </ListeningProvider>
  )
}

const PLAYER_BAR = playerBarOf(sampleReviewState({}))

async function renderLoadedPlayerBar() {
  const audio = stubAudioContext()
  const { responsesByPath } = stubFetchByPath({
    '/api/v1/jobs/job-1/playback': { status: 200, body: PLAYBACK },
  })
  // A wrapper, so that a later render keeps the loaded queries.
  const queryClient = new QueryClient()
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  const { rerender } = render(PLAYER_BAR, { wrapper })
  await waitFor(() => expect(screen.getByRole('button', { name: 'Play' })).toBeEnabled())
  return { audio, rerender, responsesByPath }
}

describe('PlayerBar', () => {
  it('plays and stops with the button', async () => {
    const { audio } = await renderLoadedPlayerBar()

    await userEvent.click(screen.getByRole('button', { name: 'Play' }))
    expect(audio.tones).toEqual([
      { frequencyHertz: 440, startSeconds: 0, endSeconds: 4 },
      { frequencyHertz: 880, startSeconds: 4, endSeconds: 8 },
    ])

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

    // Three of the first note's four quarters are left, at half of 60 a minute, from second 1.
    expect(audio.tones.at(-2)).toEqual({ frequencyHertz: 440, startSeconds: 1, endSeconds: 7 })
  })

  it('offers to play again after the end', async () => {
    const { audio } = await renderLoadedPlayerBar()
    await userEvent.click(screen.getByRole('button', { name: 'Play' }))

    act(() => audio.endTones())

    expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()
  })

  it('marks what sounds for the score and follows it', async () => {
    await renderLoadedPlayerBar()

    await userEvent.click(screen.getByRole('button', { name: 'Play' }))
    expect(screen.getByTestId('sounding')).toHaveTextContent('a')

    await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
    expect(screen.getByTestId('sounding')).toBeEmptyDOMElement()
  })

  it('plays from the selected note, or only its bar', async () => {
    const { audio } = await renderLoadedPlayerBar()
    const secondAlone = { frequencyHertz: 880, startSeconds: 0, endSeconds: 4 }

    await userEvent.click(screen.getByRole('button', { name: 'Select the second note' }))
    await userEvent.click(screen.getByRole('button', { name: 'Play' }))
    expect(audio.tones).toEqual([secondAlone])

    await userEvent.click(screen.getByRole('button', { name: 'Play the bar of the second note' }))
    expect(audio.tones).toEqual([secondAlone, secondAlone])
  })

  it('sounds the selected note when its pitch is changed', async () => {
    const { audio, rerender, responsesByPath } = await renderLoadedPlayerBar()
    await userEvent.click(screen.getByRole('button', { name: 'Select the second note' }))
    const lowered = playbackWithSecondPitch(69)
    responsesByPath.set('/api/v1/jobs/job-1/playback', { status: 200, body: lowered })

    rerender(playerBarOf(sampleReviewState({ score_version: 2 })))

    await waitFor(() => expect(audio.tones).toHaveLength(1))
    expect(audio.tones[0]?.frequencyHertz).toBe(440)
  })

  it('shows the scan of the bar when asked to', async () => {
    const { responsesByPath } = await renderLoadedPlayerBar()
    const box = { x0: 0.1, y0: 0.1, x1: 0.4, y1: 0.3 }
    const place = { element_id: 'a', page_number: 2, bar_box: box, note_box: box }
    responsesByPath.set('/api/v1/jobs/job-1/note-places?version=1', {
      status: 200,
      body: { notes: [{ ...place, reading: null }] },
    })

    await userEvent.click(screen.getByRole('checkbox', { name: 'Show the scan of the bar' }))

    expect(
      await screen.findByRole('img', { name: 'The bar on page 2 of the uploaded sheet' }),
    ).toBeInTheDocument()
  })

  it('stays playable while the sound of a changed score loads', async () => {
    const { rerender } = await renderLoadedPlayerBar()
    const changedScore = sampleReviewState({ score_version: 2 })

    rerender(playerBarOf(changedScore))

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

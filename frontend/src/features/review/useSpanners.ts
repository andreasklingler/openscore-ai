import { setSpanner, type SpannerKind } from '../../api/noteSigns.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import { momentsFrom } from './followingNotes.ts'
import type { SpannerAction } from './noteQueueTypes.ts'
import type { NoteSteps } from './noteSteps.ts'
import { useSentValues } from './useSentValues.ts'

export const SPANNER_KINDS: readonly SpannerKind[] = ['slur', 'crescendo', 'diminuendo']

/** MuseScore's keys; Shift with an arrow moves the end, as it stretches a selection there. */
const ACTIONS_BY_KEY: Readonly<Record<string, SpannerAction['action']>> = {
  s: 'slur',
  '<': 'crescendo',
  '>': 'diminuendo',
  'Shift+ArrowRight': 'longer',
  'Shift+ArrowLeft': 'shorter',
}

export function spannerActionOfKey(key: string): SpannerAction['action'] | undefined {
  return ACTIONS_BY_KEY[key]
}

/** S, < and > switch one on or off, so a held key must not repeat them. */
export function isSpannerToggleKey(key: string): boolean {
  const action = spannerActionOfKey(key)
  return action !== undefined && action !== 'longer' && action !== 'shorter'
}

type Start = { place: NotePlace; kind: SpannerKind }

export function useSpanners({
  jobId,
  placesVersion,
  noteSteps,
}: {
  jobId: string
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const sent = useSentValues<string | null>({ placesVersion, noteSteps })

  function keyOf({ place, kind }: Start): string {
    return `${place.element_id}#${kind}`
  }

  function spannerEndOf({ place, kind }: Start): string | null {
    const loaded = place.spanners.find((spanner) => spanner.kind === kind)
    const key = keyOf({ place, kind })
    return sent.shownValue({ key, loaded: loaded?.end_element_id ?? null })
  }

  function send({ place, kind, expected, end }: Start & Ends): void {
    const note = { jobId, elementId: place.element_id, expected, spannerKind: kind }
    const change = { ...note, expectedEndElementId: spannerEndOf({ place, kind }) }
    const save = (scoreVersion: number) =>
      setSpanner({ ...change, endElementId: end, scoreVersion })
    sent.send({ key: keyOf({ place, kind }), value: end, save })
  }

  /** A new one reaches the next note; one that is there is taken off. */
  function toggle({ place, kind, expected, moments }: Start & Reach): void {
    const current = spannerEndOf({ place, kind })
    const next = moments[1]?.element_id ?? null
    const end = current === null ? next : null
    if (end !== current) {
      send({ place, kind, expected, end })
    }
  }

  /** Lengthening and shortening move the end of each one that starts here by a note. */
  function moveEnds({ place, step, expected, moments }: Move & Reach): void {
    for (const kind of SPANNER_KINDS) {
      const current = spannerEndOf({ place, kind })
      const position = moments.findIndex((moment) => moment.element_id === current)
      const moved = position > 0 ? moments[position + step] : undefined
      // Shortened to its own note it would be gone; S, < or > does that.
      if (moved !== undefined && moved !== moments[0]) {
        send({ place, kind, expected, end: moved.element_id })
      }
    }
  }

  function changeSpanner({
    place,
    places,
    action,
    expected,
  }: SpannerAction & { expected: NoteReading }): void {
    const moments = momentsFrom({ place, places })
    if (action === 'longer' || action === 'shorter') {
      moveEnds({ place, step: action === 'longer' ? 1 : -1, expected, moments })
    } else {
      toggle({ place, kind: action, expected, moments })
    }
  }

  return { spannerEndOf, changeSpanner, forgetAll: sent.forgetAll }
}

type Ends = { expected: NoteReading; end: string | null }
type Reach = { expected: NoteReading; moments: readonly NotePlace[] }
type Move = { place: NotePlace; step: 1 | -1 }

import { useState } from 'react'

import type { NoteSteps } from './noteSteps.ts'

/** A changed value, shown until places of the version that holds it are loaded. */
type SentValue<Value> = {
  value: Value
  /** Null while it is not saved. */
  savedAsVersion: number | null
}

/** Values of notes that the user changed, shown at once and saved in order behind. */
export function useSentValues<Value>({
  placesVersion,
  noteSteps,
}: {
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const [sent, setSent] = useState<ReadonlyMap<string, SentValue<Value>>>(new Map())

  function shownValue({ elementId, loaded }: { elementId: string; loaded: Value }): Value {
    const local = sent.get(elementId)
    if (local === undefined) {
      return loaded
    }
    const placesHoldIt = local.savedAsVersion !== null && placesVersion >= local.savedAsVersion
    return placesHoldIt ? loaded : local.value
  }

  function forgetAll(): void {
    setSent(new Map())
  }

  function send({
    elementId,
    value,
    save,
  }: {
    elementId: string
    value: Value
    save: (scoreVersion: number) => Promise<void>
  }): void {
    setSent((values) => new Map(values).set(elementId, { value, savedAsVersion: null }))
    async function saveAndRemember(scoreVersion: number): Promise<void> {
      await save(scoreVersion)
      // A later entry may be waiting by now; it stays.
      setSent((values) => {
        const isLatest = values.get(elementId)?.value === value
        const saved = { value, savedAsVersion: scoreVersion + 1 }
        return isLatest ? new Map(values).set(elementId, saved) : values
      })
    }
    noteSteps.sendInOrder(saveAndRemember, { onRefused: forgetAll })
  }

  return { shownValue, send, forgetAll }
}

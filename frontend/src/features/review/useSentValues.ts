import { useState } from 'react'

import type { NoteSteps } from './noteSteps.ts'

/** A changed value, shown until places of the version that holds it are loaded. */
type SentValue<Value> = {
  value: Value
  /** Null while it is not saved. */
  savedAsVersion: number | null
}

/** Values under a key, such as a note's id, that the user changed, shown at once and saved in order behind. */
export function useSentValues<Value>({
  placesVersion,
  noteSteps,
}: {
  placesVersion: number
  noteSteps: NoteSteps
}) {
  const [sent, setSent] = useState<ReadonlyMap<string, SentValue<Value>>>(new Map())

  function shownValue({ key, loaded }: { key: string; loaded: Value }): Value {
    const local = sent.get(key)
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
    key,
    value,
    save,
  }: {
    key: string
    value: Value
    save: (scoreVersion: number) => Promise<void>
  }): void {
    setSent((values) => new Map(values).set(key, { value, savedAsVersion: null }))
    async function saveAndRemember(scoreVersion: number): Promise<void> {
      await save(scoreVersion)
      // A later entry may be waiting by now; it stays.
      setSent((values) => {
        const isLatest = values.get(key)?.value === value
        const saved = { value, savedAsVersion: scoreVersion + 1 }
        return isLatest ? new Map(values).set(key, saved) : values
      })
    }
    noteSteps.sendInOrder(saveAndRemember, { onRefused: forgetAll })
  }

  return { shownValue, send, forgetAll }
}

import type { ReviewIssueResponse, VoiceResponse } from '../../api/apiClient.ts'

export type DoubtfulVoicesInput = {
  /** Every voice of the score, ticked or not. */
  voices: readonly VoiceResponse[]
  chosenVoices: readonly VoiceResponse[]
  openIssues: readonly ReviewIssueResponse[]
}

function describePlaces(count: number): string {
  return count === 1 ? '1 doubtful place is' : `${count} doubtful places are`
}

/**
 * One warning for each chosen voice that still has places the user has to decide. What the app
 * handled itself is not counted.
 */
export function doubtWarnings({ voices, chosenVoices, openIssues }: DoubtfulVoicesInput): string[] {
  const casesOfUser = openIssues.filter((issue) => !issue.is_handled_automatically)
  const voiceNames = [...new Set(chosenVoices.map((voice) => voice.name))]
  const warnings: string[] = []
  for (const voiceName of voiceNames) {
    // The review names no part when the score has only one: every case is about that voice.
    const isOnlyVoice = voices.length === 1
    const count = casesOfUser.filter((issue) => isOnlyVoice || issue.part_name === voiceName).length
    if (count > 0) {
      warnings.push(`${describePlaces(count)} left in ${voiceName}.`)
    }
  }
  return warnings
}

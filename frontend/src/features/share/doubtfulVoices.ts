import type { ReviewIssueResponse, VoiceResponse } from '../../api/apiClient.ts'

export type DoubtfulVoicesInput = {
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
export function doubtWarnings({ chosenVoices, openIssues }: DoubtfulVoicesInput): string[] {
  const casesOfUser = openIssues.filter((issue) => !issue.is_handled_automatically)
  const voiceNames = [...new Set(chosenVoices.map((voice) => voice.name))]
  const warnings: string[] = []
  for (const voiceName of voiceNames) {
    const count = casesOfUser.filter((issue) => issue.part_name === voiceName).length
    if (count > 0) {
      warnings.push(`${describePlaces(count)} left in ${voiceName}.`)
    }
  }
  return warnings
}

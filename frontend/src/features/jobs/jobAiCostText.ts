import type { JobResponse, JobState } from '../../api/apiClient.ts'

const STATES_WITH_A_READ_SHEET: ReadonlySet<JobState> = new Set([
  'ready_for_review',
  'retrying_page',
  'reviewed',
])
const SMALLEST_SHOWN_COST_USD = 0.01
const TOKEN_FORMAT = new Intl.NumberFormat('en-US')
const COST_FORMAT = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })

function describeCost(costUsd: number): string {
  if (costUsd < SMALLEST_SHOWN_COST_USD) {
    return `less than ${COST_FORMAT.format(SMALLEST_SHOWN_COST_USD)}`
  }
  return `about ${COST_FORMAT.format(costUsd)}`
}

/**
 * What reading the job's sheet with the AI cost so far, or null when there is nothing to say: the
 * usage was not recorded, or no call was made yet.
 */
export function describeAiCost(job: JobResponse): string | null {
  const usage = job.ai_usage
  if (usage === null) {
    return null
  }
  if (usage.input_tokens + usage.output_tokens === 0) {
    return STATES_WITH_A_READ_SHEET.has(job.state) ? 'AI reading cost: no new cost' : null
  }
  const inputText = TOKEN_FORMAT.format(usage.input_tokens)
  const outputText = TOKEN_FORMAT.format(usage.output_tokens)
  const tokenText = `${inputText} input and ${outputText} output tokens`
  if (usage.cost_usd === null) {
    return `AI reading: ${tokenText} (no price set)`
  }
  return `AI reading cost: ${describeCost(usage.cost_usd)} · ${tokenText}`
}

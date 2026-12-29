import type { CheckEstimate, CheckProgress, Proposal } from '../../api/checks.ts'
import { describeCost } from '../../lib/jobAiCostText.ts'

const CERTAINTY_TEXTS: Readonly<Record<Proposal['certainty'], string>> = {
  sure: 'The AI is sure',
  likely: 'The AI thinks this is likely',
  unsure: 'The AI is not sure',
}

export function describeCertainty(certainty: Proposal['certainty']): string {
  return CERTAINTY_TEXTS[certainty]
}

function describeBarCount(barCount: number): string {
  return barCount === 1 ? '1 bar' : `${barCount} bars`
}

/** The label of the Check button, with what it costs before it is pressed. */
export function describeCheckButton(estimate: CheckEstimate): string {
  if (!estimate.is_ai_enabled) {
    return 'AI checks are switched off'
  }
  if (estimate.bar_count === 0) {
    return 'Nothing in doubt here'
  }
  const bars = `Check ${describeBarCount(estimate.bar_count)}`
  if (estimate.cost_usd === null) {
    return bars
  }
  return `${bars} (${describeCost(estimate.cost_usd)})`
}

/** The progress line, or null when there is nothing to say any more. */
export function describeProgress(progress: CheckProgress): string | null {
  const unjudged = `${describeBarCount(progress.unjudged_count)} could not be checked.`
  if (progress.state === 'running') {
    const doneCount = progress.judged_count + progress.unjudged_count
    return `Checking: ${doneCount} of ${describeBarCount(progress.bar_count)} done.`
  }
  if (progress.state === 'failed') {
    const leftCount = progress.bar_count - progress.judged_count
    return `The check stopped early; ${describeBarCount(leftCount)} not checked.`
  }
  if (progress.state === 'cancelled') {
    return 'The check was cancelled.'
  }
  return progress.unjudged_count === 0 ? 'The check is done.' : `The check is done. ${unjudged}`
}

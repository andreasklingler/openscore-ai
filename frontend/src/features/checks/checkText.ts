import type { CheckEstimate, CheckProgress, Proposal } from './checksApi.ts'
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

/** How far a running check is, or how it ended. */
export function describeProgress(progress: CheckProgress): string {
  if (progress.state === 'running') {
    const doneCount = progress.judged_count + progress.unjudged_count
    return `Checking: ${doneCount} of ${describeBarCount(progress.bar_count)} done.`
  }
  const notChecked = `${describeBarCount(progress.bar_count - progress.judged_count)} not checked.`
  if (progress.state === 'failed') {
    return `The check stopped early; ${notChecked}`
  }
  if (progress.state === 'cancelled') {
    return `The check was cancelled; ${notChecked}`
  }
  if (progress.unjudged_count === 0) {
    return 'The check is done.'
  }
  return `The check is done. ${describeBarCount(progress.unjudged_count)} could not be checked.`
}

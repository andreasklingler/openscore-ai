import type { CheckBasis, CheckEstimate, CheckProgress, Proposal } from './checksApi.ts'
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

function labelWithCost({ label, estimate }: { label: string; estimate: CheckEstimate }): string {
  if (estimate.cost_usd === null) {
    return label
  }
  return `${label} (${describeCost(estimate.cost_usd)})`
}

/** The label of a button that asks the AI, with what it costs before it is pressed. */
export function describeCheckButton({
  estimate,
  basis,
}: {
  estimate: CheckEstimate
  basis: CheckBasis
}): string {
  const texts = buttonTexts({ basis, barCount: describeBarCount(estimate.bar_count) })
  if (!estimate.is_ai_enabled) {
    return texts.switchedOff
  }
  if (estimate.bar_count === 0) {
    return texts.nothingToAsk
  }
  return labelWithCost({ label: texts.action, estimate })
}

function buttonTexts({ basis, barCount }: { basis: CheckBasis; barCount: string }) {
  switch (basis.kind) {
    case 'doubts':
      return {
        switchedOff: 'AI checks are switched off',
        nothingToAsk: 'Nothing in doubt here',
        action: `Check ${barCount}`,
      }
    case 'sheet':
      return {
        switchedOff: `Compare with ${basis.name}: AI checks are switched off`,
        nothingToAsk: `Nothing to compare with ${basis.name} here`,
        action: `Compare ${barCount} with ${basis.name}`,
      }
    case 'fact':
      return {
        switchedOff: 'AI checks are switched off',
        nothingToAsk: 'No notes to check here',
        action: `Ask about ${barCount}`,
      }
  }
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

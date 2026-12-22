import { describe, expect, it } from 'vitest'

import { sampleJob } from '../../testing/sampleJobs.ts'
import { describeAiCost } from './jobAiCostText.ts'

const USAGE = { input_tokens: 8006, output_tokens: 20973, cost_usd: 0.2257 }

describe('describeAiCost', () => {
  it('shows the cost and the tokens', () => {
    const job = sampleJob({ ai_usage: USAGE })

    expect(describeAiCost(job)).toBe(
      'AI reading cost: about $0.23 · 8,006 input and 20,973 output tokens',
    )
  })

  it('says when the cost is below a cent', () => {
    const job = sampleJob({ ai_usage: { ...USAGE, cost_usd: 0.002 } })

    expect(describeAiCost(job)).toContain('less than $0.01')
  })

  it('shows only the tokens when no price is set', () => {
    const job = sampleJob({ ai_usage: { ...USAGE, cost_usd: null } })

    expect(describeAiCost(job)).toBe(
      'AI reading: 8,006 input and 20,973 output tokens (no price set)',
    )
  })

  it('says there is no new cost for a sheet read from stored results', () => {
    const job = sampleJob({
      state: 'ready_for_review',
      ai_usage: { input_tokens: 0, output_tokens: 0, cost_usd: 0 },
    })

    expect(describeAiCost(job)).toBe('AI reading cost: no new cost')
  })

  it('says nothing before the first call', () => {
    const job = sampleJob({
      state: 'uploaded',
      ai_usage: { input_tokens: 0, output_tokens: 0, cost_usd: 0 },
    })

    expect(describeAiCost(job)).toBeNull()
  })

  it('says nothing when the usage was not recorded', () => {
    expect(describeAiCost(sampleJob({ ai_usage: null }))).toBeNull()
  })
})

import type { CheckBasis } from './checksApi.ts'

export type FactKind = 'unison' | 'repeat' | 'key' | 'other'

/** What the user has picked and typed so far. */
export type FactDraft = {
  kind: FactKind
  detail: string
}

type FactKindTexts = {
  label: string
  /** Null if the kind needs no further words. */
  detailLabel: string | null
}

export const FACT_KINDS: Readonly<Record<FactKind, FactKindTexts>> = {
  unison: { label: 'These voices sing in unison', detailLabel: null },
  repeat: { label: 'Same as other bars', detailLabel: 'From bar' },
  key: { label: 'The key is', detailLabel: 'Key, for example D major' },
  other: { label: 'Something else', detailLabel: 'In your words' },
}

export function isFactKind(value: string): value is FactKind {
  return Object.hasOwn(FACT_KINDS, value)
}

type Fact = Extract<CheckBasis, { kind: 'fact' }>

function statedFact(statement: string): Fact {
  return { kind: 'fact', statement, sameAsBarIndex: null }
}

function repeatFact(barNumberText: string): Fact | null {
  const barNumber = Number(barNumberText)
  if (!Number.isInteger(barNumber) || barNumber < 1) {
    return null
  }
  const statement = `The selected bars repeat the bars from bar ${barNumber} on.`
  return { kind: 'fact', statement, sameAsBarIndex: barNumber - 1 }
}

/** The fact to send, or null while the user still has to fill it in. */
export function factOfDraft({ kind, detail }: FactDraft): Fact | null {
  if (kind === 'unison') {
    return statedFact('The selected voices sing the same notes here, in unison.')
  }
  if (kind === 'repeat') {
    return repeatFact(detail)
  }
  const words = detail.trim()
  if (words === '') {
    return null
  }
  return statedFact(kind === 'key' ? `The key here is ${words}.` : words)
}

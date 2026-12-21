import { describe, expect, it } from 'vitest'

import { scoreMetadataLine } from './scoreMetadataLine.ts'

describe('scoreMetadataLine', () => {
  it('joins title, composer and date in that order', () => {
    const line = scoreMetadataLine({
      title: 'Ave verum',
      composer: 'W. A. Mozart',
      date_text: 'Ostern 1891',
    })

    expect(line).toBe('Ave verum · W. A. Mozart · Ostern 1891')
  })

  it('leaves out what the sheet does not show', () => {
    const line = scoreMetadataLine({ title: null, composer: '  ', date_text: '1891' })

    expect(line).toBe('1891')
  })

  it('trims the values it joins', () => {
    const line = scoreMetadataLine({ title: ' Ave verum ', composer: null, date_text: '1891 ' })

    expect(line).toBe('Ave verum · 1891')
  })

  it('is null when nothing is known', () => {
    expect(scoreMetadataLine({ title: null, composer: null, date_text: null })).toBeNull()
  })
})

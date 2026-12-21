import { describe, expect, it } from 'vitest'

import { findColorLiterals } from './colorLiterals.ts'

describe('findColorLiterals', () => {
  it('finds hex colours of every length', () => {
    const css = '.a { color: #fff; border-color: #c62828; background: #11223344; }'

    expect(findColorLiterals(css)).toEqual(['#fff', '#c62828', '#11223344'])
  })

  it('finds colour functions', () => {
    const css = '.a { color: rgb(0 0 0); background: rgba(0, 0, 0, 0.5); fill: hsl(0 0% 0%); }'

    expect(findColorLiterals(css)).toEqual(['rgb(', 'rgba(', 'hsl('])
  })

  it('finds named colours in any case', () => {
    const css = '.a { color: White; border: 1px solid red; }'

    expect(findColorLiterals(css)).toEqual(['White', 'red'])
  })

  it('finds literals inside media queries', () => {
    const css = '@media (min-width: 64rem) { .a { color: navy; } }'

    expect(findColorLiterals(css)).toEqual(['navy'])
  })

  it('allows tokens, transparent, currentColor, inherit and color-mix of tokens', () => {
    const css = `
      .a {
        color: var(--color-text);
        border: 1px solid currentColor;
        background: transparent;
        outline-color: inherit;
        fill: color-mix(in srgb, var(--color-accent) 14%, transparent);
      }
    `

    expect(findColorLiterals(css)).toEqual([])
  })

  it('ignores colour words in selectors, property names, token names and comments', () => {
    const css = `
      /* was #d6336c, a red */
      .white, .red:hover { white-space: nowrap; color: var(--color-red); }
    `

    expect(findColorLiterals(css)).toEqual([])
  })
})

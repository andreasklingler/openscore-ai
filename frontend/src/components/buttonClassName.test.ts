import { describe, expect, it } from 'vitest'

import { buttonClassName } from './buttonClassName.ts'

describe('buttonClassName', () => {
  it('gives the two variants different classes', () => {
    const primaryClassName = buttonClassName({ variant: 'primary', isMainAction: false })
    const secondaryClassName = buttonClassName({ variant: 'secondary', isMainAction: false })

    expect(primaryClassName).not.toBe(secondaryClassName)
  })

  it('adds a class for main actions', () => {
    const plainClassName = buttonClassName({ variant: 'primary', isMainAction: false })
    const mainActionClassName = buttonClassName({ variant: 'primary', isMainAction: true })

    expect(mainActionClassName).not.toBe(plainClassName)
  })
})

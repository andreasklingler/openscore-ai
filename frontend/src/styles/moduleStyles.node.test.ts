// @vitest-environment node
// Reads the CSS files from disk: Vitest replaces CSS imports with empty modules.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import { findColorLiterals } from '../testing/colorLiterals.ts'

const SOURCE_DIRECTORY = fileURLToPath(new URL('..', import.meta.url))
const MODULE_STYLE_SUFFIX = '.module.css'

function findModuleStylePaths(): string[] {
  const relativePaths = readdirSync(SOURCE_DIRECTORY, { recursive: true, encoding: 'utf8' })
  return relativePaths.filter((relativePath) => relativePath.endsWith(MODULE_STYLE_SUFFIX)).sort()
}

const moduleStylePaths = findModuleStylePaths()

describe('CSS modules', () => {
  it('are found', () => {
    expect(moduleStylePaths.length).toBeGreaterThan(0)
  })

  it('would not let a colour written into a module pass', () => {
    expect(findColorLiterals('.a { color: #fff; fill: red; }')).toEqual(['#fff', 'red'])
  })

  it.each(moduleStylePaths)('%s takes colours only from design tokens', (moduleStylePath) => {
    const css = readFileSync(join(SOURCE_DIRECTORY, moduleStylePath), 'utf8')

    expect(findColorLiterals(css)).toEqual([])
  })
})

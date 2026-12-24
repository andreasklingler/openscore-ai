// @vitest-environment node
// The folder rules of the frontend, see docs/conventions.md, section 2. Which code may import
// which is checked by dependency-cruiser, the file length by oxlint (.oxlintrc.json).
import { execFileSync } from 'node:child_process'
import { readdirSync } from 'node:fs'
import { posix } from 'node:path'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

const SOURCE_DIRECTORY = fileURLToPath(new URL('..', import.meta.url)).replaceAll('\\', '/')
const DEPENDENCY_CRUISER = fileURLToPath(
  new URL('../../node_modules/dependency-cruiser/bin/dependency-cruiser.mjs', import.meta.url),
)
const SCRIPT_FILE = /\.[cm]?[jt]sx?$/
const TEST_FILE = /\.test\.tsx?$/

/** Every file of `src`, relative to `src`. */
function findFiles(): string[] {
  return readdirSync(SOURCE_DIRECTORY, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => posix.join(entry.parentPath.replaceAll('\\', '/'), entry.name))
    .map((path) => posix.relative(SOURCE_DIRECTORY, path))
    .sort()
}

function cruisedSources(report: unknown): string[] {
  const isObject = (value: unknown): value is object => typeof value === 'object' && value !== null
  if (!isObject(report) || !('modules' in report) || !Array.isArray(report.modules)) {
    return []
  }
  return report.modules.flatMap((module: unknown) =>
    isObject(module) && 'source' in module && typeof module.source === 'string'
      ? [module.source]
      : [],
  )
}

const allFiles = findFiles()
const sourceFiles = allFiles.filter(
  (path) => SCRIPT_FILE.test(path) && !TEST_FILE.test(path) && path !== 'testSetup.ts',
)
const sourceFolders = sourceFiles.map((path) => posix.dirname(path))

/** The files dependency-cruiser read, relative to `src`. */
function filesSeenByDependencyCheck(): string[] {
  const output = execFileSync(
    process.execPath,
    [DEPENDENCY_CRUISER, 'src', '--config', '.dependency-cruiser.cjs', '--output-type', 'json'],
    { cwd: posix.join(SOURCE_DIRECTORY, '..'), encoding: 'utf8', maxBuffer: 2 ** 25 },
  )
  const report: unknown = JSON.parse(output)
  return cruisedSources(report).map((source) => source.replace(/^src\//, ''))
}

describe('the frontend structure', () => {
  // dependency-cruiser does not fail on a file it cannot read, it leaves it out.
  it('has its dependencies checked for every source file', () => {
    const seenFiles = new Set(filesSeenByDependencyCheck())

    expect(sourceFiles.filter((path) => !seenFiles.has(path))).toEqual([])
  })

  it('has only the entry points loose in src, and only features in features', () => {
    const looseFiles = allFiles.filter((path) => {
      const depth = path.split('/').length
      return depth === 1 || (path.startsWith('features/') && depth === 2)
    })

    expect(looseFiles).toEqual(['main.tsx', 'testSetup.ts'])
  })

  it('has folders that hold files or folders, not both', () => {
    const mixedFolders = sourceFolders.filter(
      (folder) => folder !== '.' && sourceFolders.some((other) => other.startsWith(`${folder}/`)),
    )

    expect(mixedFolders).toEqual([])
  })
})

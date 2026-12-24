// @vitest-environment node
// The structure rules of the frontend, see docs/conventions.md, section 2.
import { readdirSync, readFileSync } from 'node:fs'
import { posix } from 'node:path'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import { ALLOWED_DEPENDENCIES, CROWDED_FOLDERS, LONG_FILES } from './structureRules.ts'

const MOST_FILES_PER_FOLDER = 10
const MOST_LINES_PER_FILE = 200
const SOURCE_DIRECTORY = fileURLToPath(new URL('..', import.meta.url))
// Written by the API type generator.
const GENERATED_FILES = ['api/generatedSchema.ts']
const SCRIPT_FILE = /\.[cm]?[jt]sx?$/
const TEST_FILE = /\.test\.[cm]?[jt]sx?$/
// Reads `import` and `export ... from` paths. Other ways to reach a file (`import.meta.glob`,
// `new URL(...)`, CSS `@import`) are not seen; leave those to review.
const IMPORT_PATTERN = /(?:from\s+|import\s+|import\(\s*)['"](\.[^'"]*)['"]/g

/** Every file of `src`, relative to `src`. */
function findFiles(): string[] {
  return readdirSync(SOURCE_DIRECTORY, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => posix.join(entry.parentPath.replaceAll('\\', '/'), entry.name))
    .map((path) => posix.relative(SOURCE_DIRECTORY.replaceAll('\\', '/'), path))
    .sort()
}

function isTest(path: string): boolean {
  return TEST_FILE.test(path) || path === 'testSetup.ts'
}

function readSource(path: string): string {
  return readFileSync(posix.join(SOURCE_DIRECTORY.replaceAll('\\', '/'), path), 'utf8')
}

/** The area of a file: its top folder, its feature, or `main`. */
function areaOf(path: string): string {
  const [top = '', second = ''] = path.split('/')
  if (!path.includes('/')) {
    return 'main'
  }
  return top === 'features' ? `features/${second}` : top
}

function importedAreas(path: string): string[] {
  return [...readSource(path).matchAll(IMPORT_PATTERN)].map((match) =>
    areaOf(posix.join(posix.dirname(path), match[1] ?? '')),
  )
}

function usedDependencies(sourceFiles: string[]): Record<string, string[]> {
  const used: Record<string, Set<string>> = {}
  for (const path of sourceFiles) {
    const area = areaOf(path)
    const areas = (used[area] ??= new Set())
    importedAreas(path)
      .filter((imported) => imported !== area)
      .forEach((imported) => areas.add(imported))
  }
  return Object.fromEntries(Object.entries(used).map(([area, areas]) => [area, [...areas].sort()]))
}

/** The areas that lie on a circle of dependencies: what is left after peeling off leaves. */
function areasOnCircles(dependencies: Record<string, string[]>): string[] {
  const remaining = new Set(Object.keys(dependencies))
  let removedOne = true
  while (removedOne) {
    removedOne = false
    for (const area of remaining) {
      if (!(dependencies[area] ?? []).some((used) => remaining.has(used))) {
        remaining.delete(area)
        removedOne = true
      }
    }
  }
  return [...remaining]
}

function fileCountByFolder(sourceFiles: string[]): [string, number][] {
  const counts = new Map<string, number>()
  for (const path of sourceFiles) {
    const folder = posix.dirname(path)
    counts.set(folder, (counts.get(folder) ?? 0) + 1)
  }
  return [...counts]
}

const allFiles = findFiles()
const scriptFiles = allFiles.filter((path) => SCRIPT_FILE.test(path))
const sourceFiles = scriptFiles.filter((path) => !isTest(path))
const testFiles = scriptFiles.filter((path) => TEST_FILE.test(path))

/** What a test imports beyond what its area allows; every test may also use `testing`. */
function forbiddenTestImports(path: string): string[] {
  const area = areaOf(path)
  const allowed = [area, 'testing', ...(ALLOWED_DEPENDENCIES[area] ?? [])]
  return importedAreas(path)
    .filter((imported) => !allowed.includes(imported))
    .map((imported) => `${path} imports ${imported}`)
}

describe('the frontend structure', () => {
  it('has each area import exactly the areas listed for it', () => {
    expect(usedDependencies(sourceFiles)).toEqual(ALLOWED_DEPENDENCIES)
  })

  it('holds tests to the same list, plus testing', () => {
    expect(testFiles.flatMap(forbiddenTestImports)).toEqual([])
  })

  it('keeps the shared areas free of features', () => {
    const sharedImports = ['components', 'lib', 'api'].flatMap(
      (area) => ALLOWED_DEPENDENCIES[area] ?? [],
    )

    expect(sharedImports.filter((area) => area.startsWith('features/'))).toEqual([])
  })

  it('has no circle of dependencies', () => {
    expect(areasOnCircles(ALLOWED_DEPENDENCIES)).toEqual([])
  })

  it('has only the entry points loose in src, and only features in features', () => {
    const looseFiles = allFiles.filter((path) => {
      const depth = path.split('/').length
      return depth === 1 || (path.startsWith('features/') && depth === 2)
    })

    expect(looseFiles).toEqual(['main.tsx', 'testSetup.ts'])
  })

  it('has folders that hold files or folders, not both', () => {
    const folders = fileCountByFolder(sourceFiles).map(([folder]) => folder)
    const mixedFolders = folders.filter(
      (folder) => folder !== '.' && folders.some((other) => other.startsWith(`${folder}/`)),
    )

    expect(mixedFolders).toEqual([])
  })

  it('has at most ten files per folder', () => {
    const crowdedFolders = fileCountByFolder(sourceFiles)
      .filter(([, count]) => count > MOST_FILES_PER_FOLDER)
      .map(([folder]) => folder)

    expect(crowdedFolders).toEqual(CROWDED_FOLDERS)
  })

  it('has no file longer than the limit', () => {
    const longFiles = sourceFiles
      .filter((path) => !GENERATED_FILES.includes(path))
      .filter((path) => readSource(path).trimEnd().split('\n').length > MOST_LINES_PER_FILE)

    expect(longFiles).toEqual(LONG_FILES)
  })
})

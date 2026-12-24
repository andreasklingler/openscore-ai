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
const IMPORT_PATTERN = /(?:from\s+|import\s+|import\(\s*)['"](\.[^'"]*)['"]/g

/** Every TypeScript file of `src` that is not a test, relative to `src`. */
function findSourceFiles(): string[] {
  return readdirSync(SOURCE_DIRECTORY, { recursive: true, encoding: 'utf8' })
    .map((path) => path.replaceAll('\\', '/'))
    .filter((path) => /\.tsx?$/.test(path) && !/\.test\.tsx?$/.test(path))
    .filter((path) => path !== 'testSetup.ts')
    .sort()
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

const sourceFiles = findSourceFiles()

describe('the frontend structure', () => {
  it('has each area import exactly the areas listed for it', () => {
    expect(usedDependencies(sourceFiles)).toEqual(ALLOWED_DEPENDENCIES)
  })

  it('has no circle of dependencies', () => {
    expect(areasOnCircles(ALLOWED_DEPENDENCIES)).toEqual([])
  })

  it('has only the entry points loose in src, and only features in features', () => {
    const looseFiles = sourceFiles.filter((path) => {
      const depth = path.split('/').length
      return depth === 1 || (path.startsWith('features/') && depth === 2)
    })

    expect(looseFiles).toEqual(['main.tsx'])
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

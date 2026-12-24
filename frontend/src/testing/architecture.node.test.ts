// @vitest-environment node
// The folder and size rules of the frontend, see docs/conventions.md, section 2.
// Which code may import which is checked by dependency-cruiser, see .dependency-cruiser.cjs.
import { execFileSync } from 'node:child_process'
import { readdirSync, readFileSync } from 'node:fs'
import { posix } from 'node:path'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import { CROWDED_FOLDERS, LONG_FILES } from './structureRules.ts'

const MOST_FILES_PER_FOLDER = 10
const MOST_LINES_PER_FILE = 200
const SOURCE_DIRECTORY = fileURLToPath(new URL('..', import.meta.url))
// Written by the API type generator.
const GENERATED_FILES = ['api/generatedSchema.ts']
const DEPENDENCY_CRUISER = fileURLToPath(
  new URL('../../node_modules/dependency-cruiser/bin/dependency-cruiser.mjs', import.meta.url),
)
const SCRIPT_FILE = /\.[cm]?[jt]sx?$/
const TEST_FILE = /\.test\.[cm]?[jt]sx?$/
/** Every file of `src`, relative to `src`. */
function findFiles(): string[] {
  return readdirSync(SOURCE_DIRECTORY, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => posix.join(entry.parentPath.replaceAll('\\', '/'), entry.name))
    .map((path) => posix.relative(SOURCE_DIRECTORY.replaceAll('\\', '/'), path))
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

function isTest(path: string): boolean {
  return TEST_FILE.test(path) || path === 'testSetup.ts'
}

function readSource(path: string): string {
  return readFileSync(posix.join(SOURCE_DIRECTORY.replaceAll('\\', '/'), path), 'utf8')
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

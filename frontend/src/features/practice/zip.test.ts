import { describe, expect, it } from 'vitest'

import { crc32, zipOfFiles } from './zip.ts'

const CONTENT = new TextEncoder().encode('123456789')

describe('crc32', () => {
  it('gives the published check value', () => {
    expect(crc32(CONTENT)).toBe(0xcbf43926)
  })
})

describe('zipOfFiles', () => {
  it('stores each file under its name and lists them at the end', async () => {
    const archive = zipOfFiles([
      { name: 'a.mp3', content: CONTENT },
      { name: 'b.mp3', content: CONTENT },
    ])

    const bytes = new Uint8Array(await archive.arrayBuffer())
    const view = new DataView(bytes.buffer)
    const end = bytes.length - 22
    expect(view.getUint32(0, true)).toBe(0x04034b50)
    expect(view.getUint16(end + 10, true)).toBe(2)
    // The end record points at the first central header.
    expect(view.getUint32(view.getUint32(end + 16, true), true)).toBe(0x02014b50)
  })
})

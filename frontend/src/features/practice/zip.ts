/*
 * A ZIP file that stores its files as they are. MP3 files do not get smaller by compressing,
 * so this needs no package. The layout is in the ZIP specification, PKWARE APPNOTE.TXT 4.3.
 */

export type ZippedFile = {
  name: string
  content: Uint8Array<ArrayBuffer>
}

const LOCAL_HEADER_SIGNATURE = 0x04034b50
const CENTRAL_HEADER_SIGNATURE = 0x02014b50
const END_SIGNATURE = 0x06054b50
const VERSION = 20
/** Bit 11: file names are UTF-8. */
const UTF8_NAMES_FLAG = 0x0800
/** 1 January 1980, the earliest date a ZIP can state; the files carry no date of their own. */
const EARLIEST_DATE = 0x21
const CRC_POLYNOMIAL = 0xedb88320

const CRC_TABLE = Array.from({ length: 256 }, (_, byte) => {
  let remainder = byte
  for (let bit = 0; bit < 8; bit += 1) {
    remainder = remainder & 1 ? CRC_POLYNOMIAL ^ (remainder >>> 1) : remainder >>> 1
  }
  return remainder >>> 0
})

export function crc32(content: Uint8Array): number {
  let crc = 0xffffffff
  for (const byte of content) {
    crc = (CRC_TABLE[(crc ^ byte) & 0xff] ?? 0) ^ (crc >>> 8)
  }
  return (crc ^ 0xffffffff) >>> 0
}

type Field = { bytes: 2 | 4; value: number }

/** Numbers one after the other, lowest byte first. */
function record(fields: readonly Field[]): Uint8Array<ArrayBuffer> {
  const length = fields.reduce((total, field) => total + field.bytes, 0)
  const bytes = new Uint8Array(length)
  const view = new DataView(bytes.buffer)
  let offset = 0
  for (const field of fields) {
    if (field.bytes === 2) {
      view.setUint16(offset, field.value, true)
    } else {
      view.setUint32(offset, field.value, true)
    }
    offset += field.bytes
  }
  return bytes
}

function two(value: number): Field {
  return { bytes: 2, value }
}

function four(value: number): Field {
  return { bytes: 4, value }
}

/** The fields that a file's local header and its central header share. */
function sharedFields({ content, nameLength }: { content: Uint8Array; nameLength: number }) {
  const size = content.length
  return [
    two(VERSION),
    two(UTF8_NAMES_FLAG),
    two(0), // stored, not compressed
    two(0), // time of day
    two(EARLIEST_DATE),
    four(crc32(content)),
    four(size), // compressed size
    four(size),
    two(nameLength),
    two(0), // no extra field
  ]
}

export function zipOfFiles(files: readonly ZippedFile[]): Blob {
  const localParts: Uint8Array<ArrayBuffer>[] = []
  const centralParts: Uint8Array<ArrayBuffer>[] = []
  let localOffset = 0
  let centralSize = 0
  for (const file of files) {
    const name = new TextEncoder().encode(file.name)
    const shared = sharedFields({ content: file.content, nameLength: name.length })
    const localHeader = record([four(LOCAL_HEADER_SIGNATURE), ...shared])
    const centralHeader = record([
      four(CENTRAL_HEADER_SIGNATURE),
      two(VERSION),
      ...shared,
      two(0), // no comment
      two(0), // disk number
      two(0), // internal attributes
      four(0), // external attributes
      four(localOffset),
    ])
    localParts.push(localHeader, name, file.content)
    centralParts.push(centralHeader, name)
    localOffset += localHeader.length + name.length + file.content.length
    centralSize += centralHeader.length + name.length
  }
  const end = record([
    four(END_SIGNATURE),
    two(0),
    two(0),
    two(files.length),
    two(files.length),
    four(centralSize),
    four(localOffset),
    two(0),
  ])
  return new Blob([...localParts, ...centralParts, end], { type: 'application/zip' })
}

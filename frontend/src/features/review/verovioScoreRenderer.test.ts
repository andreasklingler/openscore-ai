// @vitest-environment node
import { describe, expect, it } from 'vitest'

import { SAMPLE_MUSICXML } from '../../testing/sampleMusicXml.ts'
import { renderMusicXmlAsSvgPages, ScoreRenderingError } from './verovioScoreRenderer.ts'

describe('renderMusicXmlAsSvgPages', () => {
  it('keeps our note and measure ids as data-id in the drawing', async () => {
    const svgPages = await renderMusicXmlAsSvgPages(SAMPLE_MUSICXML)

    const drawing = svgPages.join('')
    expect(svgPages.length).toBeGreaterThan(0)
    expect(drawing).toContain('data-id="P1-pg1-m1"')
    expect(drawing).toContain('data-id="P1-pg1-m1-v1-e1"')
    expect(drawing).toContain('data-id="P1-pg1-m1-v1-e2"')
  })

  it('fails with a rendering error for text that is not MusicXML', async () => {
    await expect(renderMusicXmlAsSvgPages('not a score')).rejects.toThrow(ScoreRenderingError)
  })
})

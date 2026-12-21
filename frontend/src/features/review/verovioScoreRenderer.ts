import type { VerovioOptions } from 'verovio'
import type { VerovioToolkit } from 'verovio/esm'

/**
 * `svgHtml5` keeps our MusicXML ids as `data-id` on the drawn notes, rests and measures, so the
 * screen can highlight an element with `[data-id="<element id>"]` (see docs/spec/modules/review.md).
 */
const VEROVIO_OPTIONS: VerovioOptions = {
  svgHtml5: true,
  adjustPageHeight: true,
  breaks: 'auto',
  pageWidth: 1400,
  scale: 60,
  header: 'none',
  footer: 'none',
}

export class ScoreRenderingError extends Error {
  constructor() {
    super('Verovio could not read the MusicXML of the score.')
    this.name = 'ScoreRenderingError'
  }
}

let verovioToolkitPromise: Promise<VerovioToolkit> | undefined

/**
 * Load the Verovio WebAssembly module. It is several megabytes, so it is imported only when a
 * score is rendered for the first time, never with the upload page.
 */
async function loadVerovioToolkit(): Promise<VerovioToolkit> {
  const [wasmModuleExports, toolkitExports] = await Promise.all([
    import('verovio/wasm'),
    import('verovio/esm'),
  ])
  const verovioModule = await wasmModuleExports.default()
  return new toolkitExports.VerovioToolkit(verovioModule)
}

/** The one toolkit of the page, loaded on first use and loaded again if loading failed. */
async function sharedVerovioToolkit(): Promise<VerovioToolkit> {
  verovioToolkitPromise ??= loadVerovioToolkit()
  try {
    return await verovioToolkitPromise
  } catch (loadingError) {
    verovioToolkitPromise = undefined
    throw loadingError
  }
}

/** Draw a MusicXML score with Verovio, one SVG document per page of the drawing. */
export async function renderMusicXmlAsSvgPages(musicXml: string): Promise<string[]> {
  const toolkit = await sharedVerovioToolkit()
  toolkit.setOptions(VEROVIO_OPTIONS)
  const isLoaded = toolkit.loadData(musicXml)
  if (!isLoaded) {
    throw new ScoreRenderingError()
  }
  const drawnPageCount = toolkit.getPageCount()
  const svgPages: string[] = []
  for (let drawnPageNumber = 1; drawnPageNumber <= drawnPageCount; drawnPageNumber += 1) {
    svgPages.push(toolkit.renderToSVG(drawnPageNumber))
  }
  return svgPages
}

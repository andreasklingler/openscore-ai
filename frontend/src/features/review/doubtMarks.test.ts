import { describe, expect, it } from 'vitest'

import { sampleIssue } from '../../testing/sampleReview.ts'
import { doubtfulElementsOfIssues, markDoubts } from './doubtMarks.ts'

const DRAWING = `<svg><g data-id="m1" class="measure"><g class="staff" id="upper"><path></path><g data-id="n1" class="note"></g><g data-id="n2" class="note"></g></g><g class="staff" id="lower"><path></path><g data-id="n3" class="note"></g></g></g></svg>`

function drawing(): HTMLElement {
  const container = document.createElement('div')
  container.innerHTML = DRAWING
  return container
}

function markedIds({ container, selector }: { container: HTMLElement; selector: string }) {
  return [...container.querySelectorAll(selector)].map(
    (element) => element.getAttribute('data-id') ?? element.id,
  )
}

describe('doubtfulElementsOfIssues', () => {
  it('takes notes from element cases and bars from bar cases', () => {
    const noteIssue = sampleIssue({ level: 'element', target_id: 'n1' })
    const barIssue = sampleIssue({
      level: 'measure',
      target_id: 'm1',
      highlight_element_ids: ['n3'],
    })

    const doubtfulElements = doubtfulElementsOfIssues([noteIssue, barIssue])

    expect(doubtfulElements).toEqual({
      noteIds: ['n1'],
      elementIdsInDoubtfulBars: ['n3'],
      emptyBarStaves: [],
    })
  })

  it('leaves out what the app has handled itself', () => {
    const handledIssue = sampleIssue({
      level: 'element',
      target_id: 'n1',
      is_handled_automatically: true,
    })

    const doubtfulElements = doubtfulElementsOfIssues([handledIssue])

    expect(doubtfulElements).toEqual({
      noteIds: [],
      elementIdsInDoubtfulBars: [],
      emptyBarStaves: [],
    })
  })
})

describe('markDoubts', () => {
  it('colours every doubtful note', () => {
    const container = drawing()

    markDoubts({
      drawing: container,
      doubtfulElements: {
        noteIds: ['n1', 'n3', 'missing'],
        elementIdsInDoubtfulBars: [],
        emptyBarStaves: [],
      },
    })

    expect(markedIds({ container, selector: '[data-doubtful]' })).toEqual(['n1', 'n3'])
  })

  it('marks every staff of a bar named as a whole', () => {
    const container = drawing()

    markDoubts({
      drawing: container,
      doubtfulElements: { noteIds: [], elementIdsInDoubtfulBars: ['m1'], emptyBarStaves: [] },
    })

    expect(markedIds({ container, selector: '[data-doubtful-bar]' })).toEqual(['upper', 'lower'])
  })

  it('drops the colour of a doubt that is gone', () => {
    const container = drawing()
    markDoubts({
      drawing: container,
      doubtfulElements: { noteIds: ['n1'], elementIdsInDoubtfulBars: ['m1'], emptyBarStaves: [] },
    })

    markDoubts({
      drawing: container,
      doubtfulElements: { noteIds: [], elementIdsInDoubtfulBars: [], emptyBarStaves: [] },
    })

    expect(container.querySelector('[data-doubtful], [data-doubtful-bar]')).toBeNull()
  })
})

/** Find a drawn note, rest or measure by our element id, which Verovio keeps as `data-id`. */
export function findDrawnElement({
  drawing,
  elementId,
}: {
  drawing: HTMLElement
  elementId: string
}): Element | null {
  return drawing.querySelector(`[data-id="${CSS.escape(elementId)}"]`)
}

/**
 * Scroll the container, and only it, so that the element is seen. The page stays put, so the
 * player bar under the score does not move away while playing.
 */
export function keepInView({ container, element }: { container: HTMLElement; element: Element }) {
  const shown = container.getBoundingClientRect()
  const wanted = element.getBoundingClientRect()
  const isAbove = wanted.top < shown.top
  const isBelow = wanted.bottom > shown.bottom
  if (isAbove || isBelow) {
    // A third from the top, so that the next staves are seen too.
    container.scrollTop += wanted.top - shown.top - container.clientHeight / 3
  }
}

export function removeAttributeFromAll({
  drawing,
  attribute,
}: {
  drawing: HTMLElement
  attribute: string
}): void {
  for (const markedElement of drawing.querySelectorAll(`[${attribute}]`)) {
    markedElement.removeAttribute(attribute)
  }
}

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

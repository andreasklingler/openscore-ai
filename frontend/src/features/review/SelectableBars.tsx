import { type MouseEvent, type ReactNode, useEffect, useRef } from 'react'

import type { BarSelection } from './barSelection.ts'
import { tintStaff } from './doubtMarks.ts'
import { removeAttributeFromAll } from './drawnElements.ts'

/** Clicks on these do something of their own. */
const CLICKABLE_SELECTOR = 'g.note, g.rest, g.mRest'
const SELECTED_ATTRIBUTE = 'data-selected-bar'
const TINT_CLASS = 'selectionTint'

type SelectableBarsProps = {
  selection: BarSelection | null
  /** The voices the selection is limited to; empty for all of them. */
  partIds: readonly string[]
  onClickBar: (click: { barIndex: number; isRange: boolean }) => void
  /** The drawn score. */
  children: ReactNode
}

function isPointInside({ element, x, y }: { element: Element; x: number; y: number }): boolean {
  const { left, right, top, bottom } = element.getBoundingClientRect()
  const isAcross = x >= left && x <= right
  const isDown = y >= top && y <= bottom
  return isAcross && isDown
}

/** The bar clicked on: the drawn line hit, or the bar around the empty space hit. */
function clickedBarIndex({
  drawnBars,
  event,
}: {
  drawnBars: readonly Element[]
  event: MouseEvent
}): number | null {
  const { target, clientX: x, clientY: y } = event
  if (!(target instanceof Element) || target.closest(CLICKABLE_SELECTOR) !== null) {
    return null
  }
  const hitBar = target.closest('g.measure')
  const barIndex =
    hitBar === null
      ? drawnBars.findIndex((element) => isPointInside({ element, x, y }))
      : drawnBars.indexOf(hitBar)
  return barIndex === -1 ? null : barIndex
}

/** The staves of the chosen parts. Element ids start with their part's id, e.g. "P1-pg1-m1". */
function selectedStavesOf({
  drawnBar,
  partIds,
}: {
  drawnBar: Element
  partIds: readonly string[]
}): Element[] {
  const staves = [...drawnBar.querySelectorAll(':scope > g.staff')]
  if (partIds.length === 0) {
    return staves
  }
  return staves.filter((staff) =>
    partIds.some((partId) => staff.querySelector(`[data-id^="${CSS.escape(partId)}-"]`) !== null),
  )
}

/** Clicking empty space in a bar selects it; the selected bars are marked. */
export function SelectableBars({ selection, partIds, onClickBar, children }: SelectableBarsProps) {
  const areaRef = useRef<HTMLDivElement>(null)

  function drawnBars(): Element[] {
    return [...(areaRef.current?.querySelectorAll('g.measure') ?? [])]
  }

  // After every render, since a new drawing comes without the marks.
  useEffect(() => {
    if (areaRef.current === null) {
      return
    }
    removeAttributeFromAll({ drawing: areaRef.current, attribute: SELECTED_ATTRIBUTE })
    for (const tint of areaRef.current.querySelectorAll(`.${TINT_CLASS}`)) {
      tint.remove()
    }
    if (selection === null) {
      return
    }
    for (const drawnBar of drawnBars().slice(selection.firstBar, selection.lastBar + 1)) {
      drawnBar.setAttribute(SELECTED_ATTRIBUTE, 'true')
      for (const staff of selectedStavesOf({ drawnBar, partIds })) {
        tintStaff({ staff, className: TINT_CLASS })
      }
    }
  })

  function handleClick(event: MouseEvent): void {
    const barIndex = clickedBarIndex({ drawnBars: drawnBars(), event })
    if (barIndex !== null) {
      onClickBar({ barIndex, isRange: event.shiftKey })
    }
  }

  return (
    <div ref={areaRef} onClick={handleClick}>
      {children}
    </div>
  )
}

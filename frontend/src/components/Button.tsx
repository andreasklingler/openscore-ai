import type { ComponentPropsWithoutRef } from 'react'
import { buttonClassName } from './buttonClassName.ts'
import type { ButtonVariant } from './buttonVariant.ts'
import { Kbd } from './Kbd.tsx'

type ButtonProps = Omit<ComponentPropsWithoutRef<'button'>, 'className'> & {
  variant: ButtonVariant
  /** True for the main actions of a screen, which are taller (44px instead of 40px). */
  isMainAction?: boolean
  /** The key that triggers this button, shown as a hint and announced as `aria-keyshortcuts`. */
  shortcutKey?: string
}

/**
 * A `<button>` in the app's look. It is `type="button"` unless told otherwise. The shortcut hint
 * is hidden from screen readers, so the accessible name stays the button text ("Accept", not
 * "Accept A").
 */
export function Button({
  variant,
  isMainAction = false,
  shortcutKey,
  type = 'button',
  children,
  ...buttonProps
}: ButtonProps) {
  return (
    <button
      className={buttonClassName({ variant, isMainAction })}
      type={type}
      aria-keyshortcuts={shortcutKey}
      {...buttonProps}
    >
      {children}
      {shortcutKey !== undefined && <Kbd aria-hidden="true">{shortcutKey}</Kbd>}
    </button>
  )
}

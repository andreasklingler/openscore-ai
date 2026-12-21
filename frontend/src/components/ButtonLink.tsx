import type { ComponentPropsWithoutRef } from 'react'
import { buttonClassName } from './buttonClassName.ts'
import type { ButtonVariant } from './buttonVariant.ts'

type ButtonLinkProps = Omit<ComponentPropsWithoutRef<'a'>, 'className' | 'href'> & {
  variant: ButtonVariant
  /** True for the main actions of a screen, which are taller (44px instead of 40px). */
  isMainAction?: boolean
  href: string
}

/** A link that looks like a `Button` but keeps the link role, for example "Review". */
export function ButtonLink({ variant, isMainAction = false, ...linkProps }: ButtonLinkProps) {
  return <a className={buttonClassName({ variant, isMainAction })} {...linkProps} />
}

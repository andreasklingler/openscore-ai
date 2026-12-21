import type { ComponentPropsWithoutRef } from 'react'
import { buttonClassName } from './buttonClassName.ts'
import type { ButtonVariant } from './buttonVariant.ts'

type ButtonLinkProps = Omit<ComponentPropsWithoutRef<'a'>, 'className' | 'href'> & {
  variant: ButtonVariant
  href: string
}

/** A link that looks like a `Button` but keeps the link role, for example "Review". */
export function ButtonLink({ variant, ...linkProps }: ButtonLinkProps) {
  return <a className={buttonClassName(variant)} {...linkProps} />
}

import styles from './Button.module.css'
import type { ButtonVariant } from './buttonVariant.ts'

type ButtonLook = {
  variant: ButtonVariant
  /** Main actions (Upload, Accept, Keep, Retry page) are 44px high instead of 40px. */
  isMainAction: boolean
}

/** The CSS classes that make a button or a link look like a button of the given variant. */
export function buttonClassName({ variant, isMainAction }: ButtonLook): string {
  const variantClassName = variant === 'primary' ? styles.primary : styles.secondary
  const sizeClassName = isMainAction ? styles.mainAction : undefined
  return [styles.button, variantClassName, sizeClassName].join(' ').trim()
}

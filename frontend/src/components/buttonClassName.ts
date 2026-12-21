import styles from './Button.module.css'
import type { ButtonVariant } from './buttonVariant.ts'

/** The CSS classes that make a button or a link look like a button of the given variant. */
export function buttonClassName(variant: ButtonVariant): string {
  const variantClassName = variant === 'primary' ? styles.primary : styles.secondary
  return [styles.button, variantClassName].join(' ')
}

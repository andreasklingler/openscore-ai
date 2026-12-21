import type { ComponentPropsWithoutRef } from 'react'
import styles from './Kbd.module.css'

type KbdProps = Omit<ComponentPropsWithoutRef<'kbd'>, 'className'>

/** A key hint, such as the `A` on the Accept button, in the mono font. */
export function Kbd(kbdProps: KbdProps) {
  return <kbd className={styles.kbd} {...kbdProps} />
}

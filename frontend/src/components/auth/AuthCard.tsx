import type { FormEvent, ReactNode } from 'react'
import styles from './AuthCard.module.css'

interface AuthCardProps {
  title: string
  description?: string
  children?: ReactNode
  footer?: ReactNode
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void
}

export function AuthCard({ title, description, children, footer, onSubmit }: AuthCardProps) {
  const content = (
    <>
      <h1 className={styles.title}>{title}</h1>
      {description && <p className={styles.description}>{description}</p>}
      {children}
      {footer && <div className={styles.footer}>{footer}</div>}
    </>
  )

  return (
    <section className={styles.page}>
      {onSubmit ? (
        <form className={styles.card} onSubmit={onSubmit}>
          {content}
        </form>
      ) : (
        <div className={styles.card}>{content}</div>
      )}
    </section>
  )
}

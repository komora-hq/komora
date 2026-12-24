import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

/** The name of a page, also for the browser's tab, and the main thing to do there. */
export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <title>{`${title} · ${t('name')}`}</title>
      <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
      {children}
    </div>
  )
}

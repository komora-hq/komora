import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Label } from './ui/label'

/** A label above a form field, and a hint below it. Give the field `aria-describedby={hintOf(id)}`. */
export function Field({
  id,
  label,
  optional = false,
  hint,
  children,
}: {
  id: string
  label: string
  optional?: boolean
  hint?: ReactNode
  children: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>
        {label}
        {optional && (
          <span className="font-normal text-muted-foreground">({t('common.optional')})</span>
        )}
      </Label>
      {children}
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">
          {hint}
        </p>
      )}
    </div>
  )
}

import { cn } from 'cn'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { type Stage, Tick, Wheel } from './Stage'
import { Label } from './ui/label'

/** A label above a form field, and a hint below it. Give the field `aria-describedby={hintOf(id)}`. */
export function Field({
  id,
  label,
  optional = false,
  hint,
  stage,
  children,
}: {
  id: string
  label: string
  optional?: boolean
  hint?: ReactNode
  /** Shown while the AI fills in this field, and after it has. */
  stage?: Stage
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
      <div
        className={cn(
          'group/stage relative has-[select]:w-fit',
          stage && '[&>input]:pr-10 [&>textarea]:pr-10',
        )}
      >
        {children}
        {stage && (
          // Inside a text field, but next to a list, which has its arrow there.
          <span className="pointer-events-none absolute top-2.5 right-3 group-has-[select]/stage:right-auto group-has-[select]/stage:left-full group-has-[select]/stage:ml-3">
            {stage === 'working' ? <Wheel /> : <Tick label={t('itemForm.byAI')} />}
          </span>
        )}
      </div>
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">
          {hint}
        </p>
      )}
    </div>
  )
}

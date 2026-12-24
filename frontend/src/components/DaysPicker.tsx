import { cn } from 'cn'
import { ChevronLeftIcon, ChevronRightIcon } from 'lucide-react'
import { useState } from 'react'
import { DayPicker, type DateRange } from 'react-day-picker'
import { enGB, enUS, uk } from 'react-day-picker/locale'
import { useTranslation } from 'react-i18next'
import type { Dates } from '@/api/schema'
import { fromDay, toDay } from '@/days'
import { formatDate, localeOf, useLanguage } from '@/i18n'
import { buttonVariants } from './ui/button'

const LOCALES: Record<string, typeof uk | typeof enGB> = { uk, en: enGB, 'en-US': enUS }
const CHOSEN =
  'bg-primary/12 [&_button]:bg-primary [&_button]:text-primary-foreground [&_button:hover]:bg-primary'

/**
 * Choose the first and the last day of a loan. One click is enough for a single day.
 * Days on which it is lent out are crossed out.
 */
export function DaysPicker({
  booked,
  onChange,
}: {
  booked: Dates[]
  onChange: (days: Dates | undefined) => void
}) {
  const { t } = useTranslation()
  const language = useLanguage()
  const [today] = useState(() => new Date())
  const [range, setRange] = useState<DateRange>()
  const inAYear = new Date(today.getFullYear() + 1, today.getMonth(), today.getDate())
  const taken = booked.map(({ starts_on, ends_on }) => ({
    from: fromDay(starts_on),
    to: fromDay(ends_on),
  }))
  return (
    <DayPicker
      mode="range"
      locale={LOCALES[localeOf(language)] ?? LOCALES[language]}
      startMonth={today}
      endMonth={inAYear}
      disabled={[{ before: today }, { after: inAYear }, ...taken]}
      excludeDisabled
      resetOnSelect
      selected={range}
      onSelect={(range) => {
        setRange(range)
        onChange(
          range?.from && {
            starts_on: toDay(range.from),
            ends_on: toDay(range.to ?? range.from),
          },
        )
      }}
      modifiers={{ taken }}
      modifiersClassNames={{ taken: '[&_button]:line-through [&_button]:decoration-2' }}
      labels={{
        // The library writes Ukrainian dates wrongly, and does not say which days are taken.
        labelDayButton: (day, { today, taken, selected }) =>
          [
            today && t('days.today'),
            formatDate(day, language, { dateStyle: 'full' }),
            taken && t('days.taken'),
            selected && t('days.chosen'),
          ]
            .filter(Boolean)
            .join(', '),
      }}
      components={{
        Chevron: ({ orientation }) =>
          orientation === 'left' ? (
            <ChevronLeftIcon className="size-5" />
          ) : (
            <ChevronRightIcon className="size-5" />
          ),
      }}
      classNames={{
        root: 'w-full max-w-88',
        months: 'relative',
        month_caption: 'flex h-10 items-center justify-center font-medium first-letter:uppercase',
        nav: 'absolute inset-x-0 top-0 flex h-10 items-center justify-between',
        button_previous: cn(buttonVariants({ variant: 'ghost', size: 'icon' })),
        button_next: cn(buttonVariants({ variant: 'ghost', size: 'icon' })),
        month_grid: 'mt-2 w-full border-collapse',
        weekday: 'h-8 text-xs font-normal text-muted-foreground',
        week: 'h-11',
        day: 'p-0 text-center text-sm',
        day_button:
          'size-10 rounded-lg outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 disabled:pointer-events-none',
        today: 'font-bold text-primary',
        disabled: 'text-muted-foreground/60',
        range_start: `rounded-l-lg ${CHOSEN}`,
        range_middle: 'bg-primary/12',
        range_end: `rounded-r-lg ${CHOSEN}`,
      }}
    />
  )
}

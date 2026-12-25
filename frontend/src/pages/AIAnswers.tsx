import { useSuspenseQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { aiAnswersQuery } from '@/api/queries'
import type { AiAnswer, Written } from '@/api/schema'
import { Badge } from '@/components/ui/badge'
import { useCategories } from '@/categories'
import { formatDate, useLanguage } from '@/i18n'

const PARTS = ['title', 'description', 'category_id'] as const

/** What the AI service wrote about photos, next to them, to see where it goes wrong. */
export function AIAnswers() {
  const { t } = useTranslation()
  const { data } = useSuspenseQuery(aiAnswersQuery)
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <p className="text-muted-foreground">{t('admin.answers.intro')}</p>
      <p>
        {t('admin.answers.count', { count: data.answers.length })}{' '}
        {t('admin.answers.reported', { count: data.reported })}{' '}
        {t('admin.answers.neverSaved', { count: data.never_saved })}
      </p>
      <ul className="divide-y border-t">
        {data.answers.map((answer) => (
          <Answer key={answer.id} answer={answer} />
        ))}
      </ul>
    </div>
  )
}

function Answer({ answer }: { answer: AiAnswer }) {
  const { t } = useTranslation()
  const language = useLanguage()
  return (
    <li className="flex flex-wrap gap-x-8 gap-y-4 py-6">
      <div className="flex flex-[1_1_16rem] flex-wrap content-start gap-2">
        {answer.photos.map((photo, index) => (
          <img
            key={photo}
            src={`/api/photos/${photo}/small`}
            alt={t('admin.answers.photo', { number: index + 1 })}
            loading="lazy"
            className="max-h-52 max-w-full rounded-lg"
          />
        ))}
        {answer.photos_removed > 0 && (
          <p className="text-sm text-muted-foreground">
            {t('admin.answers.removed', { count: answer.photos_removed })}
          </p>
        )}
      </div>
      <div className="flex min-w-0 flex-[1_1_20rem] flex-col gap-3 break-words">
        <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          {formatDate(answer.created_at, language, {
            day: 'numeric',
            month: 'long',
            hour: 'numeric',
            minute: '2-digit',
          })}
          <span>·</span>
          <span>{answer.model}</span>
          {answer.reported_at && <Badge variant="destructive">{t('admin.answers.reportedTag')}</Badge>}
          {!answer.now && <Badge variant="secondary">{t('admin.answers.notSaved')}</Badge>}
        </p>
        <dl className="flex flex-col gap-3">
          {PARTS.map((part) => (
            <Part key={part} part={part} answer={answer} />
          ))}
        </dl>
        {answer.comment && (
          <blockquote className="border-l-3 pl-4 whitespace-pre-line">{answer.comment}</blockquote>
        )}
      </div>
    </li>
  )
}

function Part({ part, answer }: { part: keyof Written; answer: AiAnswer }) {
  const { t } = useTranslation()
  const categories = useCategories()
  const show = (value: string) =>
    part === 'category_id' ? (categories.find(({ id }) => id === value)?.name ?? value) : value
  const written = answer.written[part]
  const now = answer.now?.[part]
  return (
    <div>
      <dt className="flex items-center gap-2 font-semibold">
        {t(`admin.answers.${part}`)}
        {answer.wrong.includes(part) && (
          <Badge variant="destructive">{t('admin.answers.wrong')}</Badge>
        )}
      </dt>
      <dd className="whitespace-pre-line">{show(written)}</dd>
      {now !== undefined && now !== written && (
        <dd className="text-muted-foreground">
          {t('admin.answers.now')}{' '}
          {now ? show(now) : <em>{t('admin.answers.empty')}</em>}
        </dd>
      )}
    </div>
  )
}

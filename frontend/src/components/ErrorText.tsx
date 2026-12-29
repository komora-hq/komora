import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ApiError } from '@/api/client'
import { sessionQuery } from '@/api/queries'

/** Says what went wrong with something the person just tried, and at a limit where to get more. */
export function ErrorText({ error }: { error: Error | null }) {
  const { t } = useTranslation()
  const plansUrl = useQuery(sessionQuery).data?.plans_url
  if (!error) return null
  const limit = error instanceof ApiError ? error.limit : null
  return (
    <p role="alert" className="text-sm text-destructive">
      {t(`errors.${error instanceof ApiError ? error.code : 'unexpected'}`, { limit })}
      {limit !== null && plansUrl && (
        <>
          {' '}
          <a href={plansUrl} className="underline underline-offset-2">
            {t('errors.getMore')}
          </a>
        </>
      )}
    </p>
  )
}

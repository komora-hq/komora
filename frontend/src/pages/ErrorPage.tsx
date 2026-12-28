import { useTranslation } from 'react-i18next'
import { useRouteError } from 'react-router'
import { ApiError } from '@/api/client'
import { ButtonLink } from '@/components/ButtonLink'
import { Button } from '@/components/ui/button'

export function NotFound() {
  return <Explanation code="not_found" />
}

/** Shown in place of a page that could not be loaded. */
export function ErrorPage() {
  const error = useRouteError()
  return <Explanation code={error instanceof ApiError ? error.code : 'unexpected'} />
}

function Explanation({ code }: { code: ApiError['code'] }) {
  const { t } = useTranslation()
  const canRetry = code === 'unexpected' || code === 'signed_out'
  return (
    <div className="flex max-w-lg flex-col items-start gap-6">
      <title>{t('name')}</title>
      {canRetry ? (
        <div className="flex flex-col gap-2">
          <h1 className="text-3xl font-semibold tracking-tight">{t('errors.title')}</h1>
          <p className="text-lg text-muted-foreground">{t(`errors.${code}`)}</p>
        </div>
      ) : (
        <h1 className="text-2xl font-semibold tracking-tight text-balance">{t(`errors.${code}`)}</h1>
      )}
      {canRetry ? (
        <Button onClick={() => window.location.reload()}>{t('errors.retry')}</Button>
      ) : (
        // Loads the page anew, so that it starts from fresh data.
        <ButtonLink reloadDocument to="/communities">
          {t('errors.home')}
        </ButtonLink>
      )}
    </div>
  )
}

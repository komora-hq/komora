import { Fragment } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'
import { useSession } from '@/api/queries'
import { ButtonLink } from './ButtonLink'
import { Agreement } from './Legal'

/** One button per identity provider. Afterwards people come back here, or go to `returnTo`. */
export function SignInButtons({ returnTo }: { returnTo?: string }) {
  const { t, i18n } = useTranslation()
  const { providers } = useSession()
  const { pathname, search } = useLocation()

  const query = new URLSearchParams(search)
  const failed = query.get('signin') === 'failed'
  query.delete('signin')
  const page = query.size ? `${pathname}?${query}` : pathname
  const settings = new URLSearchParams({ return_to: returnTo ?? page, lang: i18n.language })
  const address = (id: string) => `/api/auth/login/${id}?${settings}`

  return (
    <div className="flex flex-col items-start gap-3">
      {failed && (
        <p role="alert" className="text-sm text-destructive">
          {t('signIn.failed')}
        </p>
      )}
      {providers.map(({ id, name, registration }, index) => (
        <Fragment key={id}>
          <ButtonLink
            reloadDocument
            to={address(id)}
            size="lg"
            variant={index ? 'outline' : 'default'}
          >
            {t('signIn.with', { provider: name })}
          </ButtonLink>
          {registration && (
            <ButtonLink reloadDocument to={`${address(id)}&new=true`} size="lg" variant="outline">
              {t('signIn.new')}
            </ButtonLink>
          )}
        </Fragment>
      ))}
      <Agreement />
    </div>
  )
}

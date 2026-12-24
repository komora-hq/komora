import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'
import { useSession } from '@/api/queries'
import { ButtonLink } from './ButtonLink'

/** One button per identity provider. After signing in, people come back to this page. */
export function SignInButtons() {
  const { t, i18n } = useTranslation()
  const { providers } = useSession()
  const { pathname, search } = useLocation()

  const query = new URLSearchParams(search)
  const failed = query.get('signin') === 'failed'
  query.delete('signin')
  const page = query.size ? `${pathname}?${query}` : pathname
  const settings = new URLSearchParams({ return_to: page, lang: i18n.language })

  return (
    <div className="flex flex-col items-start gap-3">
      {failed && (
        <p role="alert" className="text-sm text-destructive">
          {t('signIn.failed')}
        </p>
      )}
      {providers.map((provider, index) => (
        <ButtonLink
          key={provider.id}
          reloadDocument
          to={`/api/auth/login/${provider.id}?${settings}`}
          size="lg"
          variant={index ? 'outline' : 'default'}
        >
          {t('signIn.with', { provider: provider.name })}
        </ButtonLink>
      ))}
    </div>
  )
}

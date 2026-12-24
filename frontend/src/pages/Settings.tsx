import { useMutation } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { api } from '@/api/client'
import { useSession } from '@/api/queries'
import type { Person } from '@/api/schema'
import { ErrorText } from '@/components/ErrorText'
import { PageHead } from '@/components/PageHead'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'

export function Settings() {
  const { t } = useTranslation()
  const user = useSession().user!
  return (
    <div className="flex max-w-xl flex-col gap-8">
      <PageHead title={t('settings.title')} />
      <section aria-labelledby="emails" className="flex flex-col gap-4">
        <h2 id="emails" className="text-xl font-semibold">
          {t('settings.emails')}
        </h2>
        {user.emails === 'work' && <EmailChoices user={user} />}
        {user.emails === 'address_unconfirmed' && (
          <p>{t('settings.unconfirmed', { email: user.email })}</p>
        )}
        {user.emails === 'not_set_up' && <p>{t('settings.notSetUp')}</p>}
      </section>
    </div>
  )
}

function EmailChoices({ user }: { user: Person }) {
  const { t } = useTranslation()
  const change = useMutation({ mutationFn: api.changePreferences })
  const { email_loans, email_requests } = { ...user, ...(change.isPending && change.variables) }
  return (
    <>
      <p className="text-muted-foreground">{t('settings.sentTo', { email: user.email })}</p>
      <Label className="items-start text-base font-normal">
        <Checkbox
          checked={!!email_loans}
          onCheckedChange={(isOn) => change.mutate({ email_loans: isOn })}
        />
        {t('settings.loans')}
      </Label>
      <Label className="items-start text-base font-normal">
        <Checkbox
          checked={!!email_requests}
          onCheckedChange={(isOn) => change.mutate({ email_requests: isOn })}
        />
        {t('settings.requests')}
      </Label>
      <ErrorText error={change.error} />
    </>
  )
}

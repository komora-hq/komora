import { useMutation, useQuery } from '@tanstack/react-query'
import { DownloadIcon, ExternalLinkIcon, SendIcon } from 'lucide-react'
import { Trans, useTranslation } from 'react-i18next'
import { api } from '@/api/client'
import { sessionQuery, useSession } from '@/api/queries'
import type { Person, Preferences } from '@/api/schema'
import { ButtonLink } from '@/components/ButtonLink'
import { ConfirmButton } from '@/components/ConfirmButton'
import { ContactsForm } from '@/components/Contacts'
import { ErrorText } from '@/components/ErrorText'
import { LegalLink } from '@/components/Legal'
import { PageHead } from '@/components/PageHead'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'

export function Settings() {
  const { t } = useTranslation()
  const user = useSession().user!
  return (
    <div className="flex max-w-xl flex-col gap-12">
      <PageHead title={t('settings.title')} />
      <section aria-labelledby="contacts" className="flex flex-col gap-4">
        <h2 id="contacts" className="text-xl font-semibold">
          {t('contacts.title')}
        </h2>
        <ContactsForm contacts={user.contacts} />
      </section>
      <section aria-labelledby="emails" className="flex flex-col gap-4">
        <h2 id="emails" className="text-xl font-semibold">
          {t('settings.emails')}
        </h2>
        {user.emails === 'work' && (
          <>
            <p className="text-muted-foreground">{t('settings.sentTo', { email: user.email })}</p>
            <Choices user={user} channel="email" />
          </>
        )}
        {user.emails === 'address_unconfirmed' && (
          <p>{t('settings.unconfirmed', { email: user.email })}</p>
        )}
        {user.emails === 'not_set_up' && <p>{t('settings.notSetUp')}</p>}
      </section>
      {user.telegram !== 'not_set_up' && <Telegram user={user} />}
      <LeaderboardChoice user={user} />
      <YourData />
    </div>
  )
}

/** Their rights to see everything about them, and to have it deleted. */
function YourData() {
  const { t } = useTranslation()
  const { providers, signed_in_with } = useSession()
  const provider = providers.find(({ id }) => id === signed_in_with)
  const deleteAccount = useMutation({
    mutationFn: api.deleteAccount,
    // The identity provider signs the person out as well, then sends them to the home page.
    onSuccess: ({ redirect_to }) => window.location.assign(redirect_to ?? '/'),
  })
  return (
    <section aria-labelledby="your-data" className="flex flex-col gap-4">
      <h2 id="your-data" className="text-xl font-semibold">
        {t('yourData.title')}
      </h2>
      <p className="text-muted-foreground [&_a]:underline [&_a]:underline-offset-4">
        <Trans i18nKey="yourData.intro" components={{ privacy: <LegalLink page="privacy" /> }} />
      </p>
      <ButtonLink
        reloadDocument
        to="/api/me/data"
        download
        variant="outline"
        className="self-start"
      >
        <DownloadIcon />
        {t('yourData.download')}
      </ButtonLink>
      {provider && (
        <p className="text-muted-foreground">
          {t('yourData.provider', { provider: provider.name })}
        </p>
      )}
      {provider?.account_url && (
        <a
          href={provider.account_url}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-2 self-start underline underline-offset-4"
        >
          {t('yourData.providerLink', { provider: provider.name })}
          <ExternalLinkIcon aria-hidden className="size-4" />
        </a>
      )}
      <ConfirmButton
        variant="destructive"
        className="self-start"
        label={t('yourData.delete')}
        title={t('yourData.deleteTitle')}
        text={t('yourData.deleteText')}
        confirm={t('yourData.deleteConfirm')}
        action={deleteAccount}
      />
    </section>
  )
}

function LeaderboardChoice({ user }: { user: Person }) {
  const { t } = useTranslation()
  const change = useMutation({ mutationFn: api.changePreferences })
  const shown = change.isPending ? !!change.variables.on_leaderboard : user.on_leaderboard
  return (
    <section aria-labelledby="leaderboard" className="flex flex-col gap-4">
      <h2 id="leaderboard" className="text-xl font-semibold">
        {t('leaderboard.title')}
      </h2>
      <Label className="items-start text-base font-normal">
        <Checkbox
          checked={shown}
          onCheckedChange={(isOn) => change.mutate({ on_leaderboard: isOn })}
        />
        {t('settings.onLeaderboard')}
      </Label>
      <ErrorText error={change.error} />
    </section>
  )
}

/** What someone wants to hear about, by email or Telegram. */
function Choices({ user, channel }: { user: Person; channel: 'email' | 'telegram' }) {
  const { t } = useTranslation()
  const change = useMutation({ mutationFn: api.changePreferences })
  const loans = `${channel}_loans` as const
  const requests = `${channel}_requests` as const
  const current: Preferences = { ...user, ...(change.isPending && change.variables) }
  return (
    <>
      <Label className="items-start text-base font-normal">
        <Checkbox
          checked={!!current[loans]}
          onCheckedChange={(isOn) => change.mutate({ [loans]: isOn })}
        />
        {t('settings.loans')}
      </Label>
      <Label className="items-start text-base font-normal">
        <Checkbox
          checked={!!current[requests]}
          onCheckedChange={(isOn) => change.mutate({ [requests]: isOn })}
        />
        {t('settings.requests')}
      </Label>
      <ErrorText error={change.error} />
    </>
  )
}

function Telegram({ user }: { user: Person }) {
  const { t } = useTranslation()
  const connect = useMutation({ mutationFn: api.connectTelegram })
  const disconnect = useMutation({ mutationFn: api.disconnectTelegram })
  const waiting = user.telegram === 'not_connected' && connect.isSuccess
  // Notice when the person has pressed Start in Telegram.
  useQuery({ ...sessionQuery, refetchInterval: waiting ? 2000 : false })
  return (
    <section aria-labelledby="telegram" className="flex flex-col gap-4">
      <h2 id="telegram" className="text-xl font-semibold">
        {t('settings.telegram')}
      </h2>
      {user.telegram === 'connected' ? (
        <>
          <p className="text-muted-foreground">{t('settings.telegramConnected')}</p>
          <Choices user={user} channel="telegram" />
          <Button
            variant="outline"
            className="self-start"
            disabled={disconnect.isPending}
            onClick={() => {
              connect.reset()
              disconnect.mutate()
            }}
          >
            {t('settings.telegramDisconnect')}
          </Button>
          <ErrorText error={disconnect.error} />
        </>
      ) : (
        <>
          <p className="text-muted-foreground">{t('settings.telegramIntro')}</p>
          {waiting ? (
            <>
              <ButtonLink
                to={connect.data.url}
                target="_blank"
                rel="noreferrer"
                className="self-start"
              >
                <SendIcon />
                {t('settings.telegramOpen')}
              </ButtonLink>
              <p role="status">{t('settings.telegramPressStart')}</p>
            </>
          ) : (
            <Button
              className="self-start"
              disabled={connect.isPending}
              onClick={() => connect.mutate()}
            >
              {t('settings.telegramConnect')}
            </Button>
          )}
          <ErrorText error={connect.error} />
        </>
      )}
    </section>
  )
}

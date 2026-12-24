import { useMutation, useSuspenseQuery } from '@tanstack/react-query'
import { CheckIcon, CopyIcon, Share2Icon } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '@/api/client'
import { invitesQuery } from '@/api/queries'
import type { InviteInfo } from '@/api/schema'
import { formatDate, useLanguage } from '@/i18n'
import { ConfirmButton } from './ConfirmButton'
import { ErrorText } from './ErrorText'
import { Button } from './ui/button'
import { Input } from './ui/input'
import { Label } from './ui/label'
import { NativeSelect, NativeSelectOption } from './ui/native-select'

const LIFETIMES = [1, 7, 30] as const

export function Invites({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const { data: invites } = useSuspenseQuery(invitesQuery(slug))
  const [days, setDays] = useState<(typeof LIFETIMES)[number] | null>(7)
  const create = useMutation({ mutationFn: () => api.createInvite(slug, days) })
  return (
    <section aria-labelledby="invites" className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <h2 id="invites" className="text-xl font-semibold">
          {t('invites.title')}
        </h2>
        <p className="text-muted-foreground">{t('invites.intro')}</p>
      </div>
      {invites.length > 0 && (
        <ul className="flex flex-col gap-5">
          {invites.map((invite) => (
            <InviteLink key={invite.id} slug={slug} invite={invite} />
          ))}
        </ul>
      )}
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          create.mutate()
        }}
      >
        <div className="flex flex-col gap-2">
          <Label htmlFor="lifetime">{t('invites.lifetime')}</Label>
          <NativeSelect
            id="lifetime"
            value={days ?? ''}
            onChange={({ target }) =>
              setDays(LIFETIMES.find((lifetime) => String(lifetime) === target.value) ?? null)
            }
          >
            {LIFETIMES.map((count) => (
              <NativeSelectOption key={count} value={count}>
                {t('invites.days', { count })}
              </NativeSelectOption>
            ))}
            <NativeSelectOption value="">{t('invites.noEnd')}</NativeSelectOption>
          </NativeSelect>
        </div>
        <Button
          type="submit"
          variant={invites.length ? 'outline' : 'default'}
          disabled={create.isPending}
        >
          {t('invites.create')}
        </Button>
      </form>
      <ErrorText error={create.error} />
    </section>
  )
}

function InviteLink({ slug, invite }: { slug: string; invite: InviteInfo }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const id = useId()
  const turnOff = useMutation({ mutationFn: () => api.turnOffInvite(slug, invite.id) })
  const until =
    invite.expires_at &&
    formatDate(invite.expires_at, language, {
      day: 'numeric',
      month: 'long',
      hour: 'numeric',
      minute: '2-digit',
    })
  return (
    <li className="flex flex-col gap-2">
      <Label htmlFor={id} className="sr-only">
        {t('invites.link')}
      </Label>
      <CopyableLink id={id} url={invite.url} />
      <div className="flex items-start justify-between gap-4 text-sm text-muted-foreground">
        <p className="py-1">
          {until ? t('invites.until', { date: until }) : t('invites.untilTurnedOff')}
          {' · '}
          {t('invites.joined', { count: invite.joined_count })}
        </p>
        <ConfirmButton
          variant="ghost"
          size="sm"
          className="-mr-2.5"
          label={t('invites.turnOff')}
          title={t('invites.confirmTitle')}
          text={t('invites.confirmText')}
          action={turnOff}
        />
      </div>
    </li>
  )
}

function CopyableLink({ id, url }: { id: string; url: string }) {
  const { t } = useTranslation()
  const field = useRef<HTMLInputElement>(null)
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (!copied) return
    const timer = setTimeout(() => setCopied(false), 2000)
    return () => clearTimeout(timer)
  }, [copied])

  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
    } catch {
      field.current?.select() // Browsers only allow copying over HTTPS, so let them do it by hand.
    }
  }

  // Phones can send the link straight to a chat.
  const canShare = 'share' in navigator && window.matchMedia('(pointer: coarse)').matches
  return (
    <div className="flex flex-wrap gap-2">
      <Input
        id={id}
        ref={field}
        readOnly
        value={url}
        className="basis-full font-mono sm:flex-1 sm:basis-0"
        onFocus={(event) => event.target.select()}
      />
      {canShare && (
        <Button onClick={() => void navigator.share({ url }).catch(() => {})}>
          <Share2Icon data-icon="inline-start" />
          {t('invites.share')}
        </Button>
      )}
      <Button variant={canShare ? 'outline' : 'default'} onClick={() => void copy()}>
        {copied ? <CheckIcon data-icon="inline-start" /> : <CopyIcon data-icon="inline-start" />}
        <span aria-live="polite">{copied ? t('invites.copied') : t('invites.copy')}</span>
      </Button>
    </div>
  )
}

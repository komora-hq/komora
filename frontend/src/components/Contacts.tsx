import { useMutation } from '@tanstack/react-query'
import { MessageCircleIcon, PhoneIcon, SendIcon } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '@/api/client'
import type { Contacts } from '@/api/schema'
import { ErrorText } from './ErrorText'
import { Field } from './Field'
import { Button } from './ui/button'
import { Input } from './ui/input'

export const hasContacts = ({ phone, telegram, whatsapp }: Contacts) =>
  !!(phone || telegram || whatsapp)

// The same rules as on the server, so that mistakes show up before saving.
const isPhone = (value: string) => {
  const digits = value.replace(/\D/g, '').length
  return !value || (/^\+?[\d\s().-]+$/.test(value) && digits >= 7 && digits <= 15)
}
const telegramName = (value: string) =>
  value.trim().replace(/^(https?:\/\/)?(www\.)?(t|telegram)\.me\/|^@/, '')
const isTelegram = (value: string) =>
  !value || /^[A-Za-z][A-Za-z0-9_]{4,31}$/.test(telegramName(value))

/** Where someone fills in how others reach them. Komora has no chat. */
export function ContactsForm({ contacts, intro }: { contacts: Contacts; intro?: string }) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState(contacts)
  const [isWrong, setIsWrong] = useState(false)
  const save = useMutation({
    mutationFn: () => api.changePreferences({ contacts: draft }),
  })
  const change = (part: Partial<Contacts>) => {
    save.reset()
    setIsWrong(false)
    setDraft((before) => ({ ...before, ...part }))
  }
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        const fine = isPhone(draft.phone ?? '') && isPhone(draft.whatsapp ?? '')
        if (fine && isTelegram(draft.telegram ?? '')) save.mutate()
        else setIsWrong(true)
      }}
    >
      <p className="text-muted-foreground">{intro ?? t('contacts.intro')}</p>
      <Field id="phone" label={t('contacts.phone')} optional>
        <Input
          id="phone"
          type="tel"
          autoComplete="tel"
          placeholder="+380 67 123 45 67"
          value={draft.phone ?? ''}
          onChange={(event) => change({ phone: event.target.value })}
        />
      </Field>
      <Field id="telegram" label={t('contacts.telegram')} optional>
        <Input
          id="telegram"
          placeholder="@username"
          value={draft.telegram ?? ''}
          onChange={(event) => change({ telegram: event.target.value })}
        />
      </Field>
      <Field id="whatsapp" label={t('contacts.whatsapp')} optional>
        <Input
          id="whatsapp"
          type="tel"
          placeholder="+380 67 123 45 67"
          value={draft.whatsapp ?? ''}
          onChange={(event) => change({ whatsapp: event.target.value })}
        />
      </Field>
      {isWrong && (
        <p role="alert" className="text-sm text-destructive">
          {t('contacts.wrong')}
        </p>
      )}
      <ErrorText error={save.error} />
      <div className="flex items-center gap-3">
        <Button type="submit" variant="outline" disabled={save.isPending}>
          {t('contacts.save')}
        </Button>
        {save.isSuccess && <span role="status">{t('contacts.saved')}</span>}
      </div>
    </form>
  )
}

/** Ways to get in touch, as links that open the phone, Telegram or WhatsApp. */
export function ContactLinks({ contacts }: { contacts: Contacts }) {
  const { t } = useTranslation()
  const { phone, telegram, whatsapp } = contacts
  const linkClass = 'flex items-center gap-2 underline underline-offset-4'
  return (
    <ul className="flex flex-wrap gap-x-6 gap-y-2">
      {phone && (
        <li>
          <a href={`tel:${phone.replace(/[^\d+]/g, '')}`} className={linkClass}>
            <PhoneIcon aria-hidden className="size-4" />
            {phone}
          </a>
        </li>
      )}
      {telegram && (
        <li>
          <a
            href={`https://t.me/${telegram}`}
            target="_blank"
            rel="noreferrer"
            className={linkClass}
          >
            <SendIcon aria-hidden className="size-4" />
            {t('contacts.inTelegram', { name: `@${telegram}` })}
          </a>
        </li>
      )}
      {whatsapp && (
        <li>
          <a
            href={`https://wa.me/${whatsapp.replace(/\D/g, '')}`}
            target="_blank"
            rel="noreferrer"
            className={linkClass}
          >
            <MessageCircleIcon aria-hidden className="size-4" />
            {t('contacts.inWhatsapp')}
          </a>
        </li>
      )}
    </ul>
  )
}

import { useMutation, useSuspenseQuery, type UseMutationResult } from '@tanstack/react-query'
import { type FormEvent, type ReactNode, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '@/api/client'
import { serverSettingsQuery } from '@/api/queries'
import type {
  AiCheck,
  AiSettingsChange,
  AiSettingsInfo,
  Change,
  EmailCheck,
  EmailSettingsChange,
  EmailSettingsInfo,
  TelegramCheck,
  TelegramSettingsInfo,
} from '@/api/schema'
import { Fine, Problem } from '@/components/CheckResult'
import { ConfirmButton } from '@/components/ConfirmButton'
import { ErrorText } from '@/components/ErrorText'
import { Field } from '@/components/Field'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { formatDate, useLanguage } from '@/i18n'

const formatNumber = (value: number, language: string) =>
  value.toLocaleString(language, { maximumFractionDigits: 4 })

export function AdminSettings() {
  const { t } = useTranslation()
  const { data: settings } = useSuspenseQuery(serverSettingsQuery)
  return (
    <div className="flex max-w-2xl flex-col gap-14">
      <p className="text-muted-foreground">
        {t('admin.intro', { admins: settings.admins.join(', ') })}
      </p>
      {/* A new key starts the form again from what was saved. */}
      <AIForm key={`ai-${settings.ai.changed?.at}`} saved={settings.ai} />
      <EmailForm key={`email-${settings.email.changed?.at}`} saved={settings.email} />
      <TelegramForm key={`telegram-${settings.telegram.changed?.at}`} saved={settings.telegram} />
    </div>
  )
}

/** A group of settings: where they come from, the fields, and the buttons. */
function Section({
  group,
  title,
  intro,
  changed,
  save,
  check,
  checked,
  children,
}: {
  group: 'ai' | 'email' | 'telegram'
  title: string
  intro: string
  changed: Change | null
  save: UseMutationResult<unknown, Error, void>
  check: UseMutationResult<unknown, Error, void>
  checked?: ReactNode
  children: ReactNode
}) {
  const { t } = useTranslation()
  const language = useLanguage()
  const id = useId()
  const backToEnvironment = useMutation({ mutationFn: () => api.useEnvironment(group) })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate()
  }
  return (
    <section aria-labelledby={id} className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <h2 id={id} className="text-xl font-semibold">
          {title}
        </h2>
        <p className="text-muted-foreground">{intro}</p>
      </div>
      <p className="text-sm">
        {changed
          ? t('admin.changed', {
              who: changed.by ?? t('admin.someone'),
              date: formatDate(changed.at, language, {
                day: 'numeric',
                month: 'long',
                hour: 'numeric',
                minute: '2-digit',
              }),
            })
          : t('admin.fromEnvironment')}
      </p>
      <form className="flex flex-col gap-5" onSubmit={submit}>
        {children}
        {checked}
        <ErrorText error={save.error ?? check.error} />
        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={save.isPending}>
            {save.isSuccess && !save.isPending ? t('admin.saved') : t('admin.save')}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={check.isPending}
            onClick={() => check.mutate()}
          >
            {t(`admin.check.${group}`)}
          </Button>
          {changed && (
            <ConfirmButton
              variant="ghost"
              label={t('admin.backToEnvironment')}
              title={t('admin.backToEnvironmentTitle')}
              text={t('admin.backToEnvironmentText')}
              action={backToEnvironment}
            />
          )}
        </div>
      </form>
    </section>
  )
}

/** A password or key that is never shown: it can be kept, replaced or removed. */
function SecretField({
  id,
  label,
  isSet,
  value,
  remove,
  onChange,
  onRemove,
}: {
  id: string
  label: string
  isSet: boolean
  value: string
  remove: boolean
  onChange: (value: string) => void
  onRemove: (remove: boolean) => void
}) {
  const { t } = useTranslation()
  return (
    <Field id={id} label={label} optional>
      <Input
        id={id}
        type="password"
        autoComplete="off"
        disabled={remove}
        placeholder={isSet ? t('admin.secretKept') : ''}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
      {isSet && (
        <Label className="font-normal">
          <Checkbox checked={remove} onCheckedChange={onRemove} />
          {t('admin.secretRemove')}
        </Label>
      )}
    </Field>
  )
}

/** The secret to send: left out to keep it, empty to remove it. */
const secret = (value: string, remove: boolean) => (remove ? '' : value || undefined)

function AIForm({ saved }: { saved: AiSettingsInfo }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const [form, setForm] = useState({
    url: saved.url ?? '',
    text_model: saved.text_model ?? '',
    photo_model: saved.photo_model ?? '',
    search_model: saved.search_model ?? '',
  })
  const [budget, setBudget] = useState(saved.daily_budget?.toString() ?? '')
  const [price, setPrice] = useState(String(saved.photo_price))
  const [key, setKey] = useState('')
  const [removeKey, setRemoveKey] = useState(false)
  const body = (): AiSettingsChange => ({
    url: form.url || null,
    text_model: form.text_model || null,
    photo_model: form.photo_model || null,
    search_model: form.search_model || null,
    daily_budget: budget ? Number(budget) : null,
    photo_price: Number(price),
    key: secret(key, removeKey),
  })
  const save = useMutation({ mutationFn: () => api.saveAISettings(body()) })
  const check = useMutation({ mutationFn: () => api.checkAISettings(body()) })
  const listId = useId()
  const field = (name: keyof typeof form, label: string, hint: string) => (
    <Field id={`ai-${name}`} label={label} optional hint={hint}>
      <Input
        id={`ai-${name}`}
        aria-describedby={`ai-${name}-hint`}
        autoComplete="off"
        list={name === 'url' ? undefined : listId}
        value={form[name]}
        onChange={(event) => setForm({ ...form, [name]: event.target.value.trim() })}
      />
    </Field>
  )
  const models = [form.text_model, form.photo_model, form.search_model].filter(Boolean)
  return (
    <Section
      group="ai"
      title={t('admin.ai.title')}
      intro={t('admin.ai.intro')}
      changed={saved.changed}
      save={save}
      check={check}
      checked={check.data && <AIResult result={check.data} models={models} />}
    >
      {field('url', t('admin.ai.url'), t('admin.ai.urlHint'))}
      <SecretField
        id="ai-key"
        label={t('admin.ai.key')}
        isSet={saved.key_set}
        value={key}
        remove={removeKey}
        onChange={setKey}
        onRemove={setRemoveKey}
      />
      {field('search_model', t('admin.ai.searchModel'), t('admin.ai.searchHint'))}
      {field('text_model', t('admin.ai.textModel'), t('admin.ai.textHint'))}
      {field('photo_model', t('admin.ai.photoModel'), t('admin.ai.photoHint'))}
      <div className="grid gap-5 sm:grid-cols-2">
        <Field id="ai-budget" label={t('admin.ai.budget')} optional hint={t('admin.ai.budgetHint')}>
          <Input
            id="ai-budget"
            aria-describedby="ai-budget-hint"
            type="number"
            min="0.01"
            step="any"
            inputMode="decimal"
            value={budget}
            onChange={(event) => setBudget(event.target.value)}
          />
        </Field>
        <Field id="ai-price" label={t('admin.ai.price')} hint={t('admin.ai.priceHint')}>
          <Input
            id="ai-price"
            aria-describedby="ai-price-hint"
            type="number"
            required
            min="0"
            step="any"
            inputMode="decimal"
            value={price}
            onChange={(event) => setPrice(event.target.value)}
          />
        </Field>
      </div>
      <p className="text-sm text-muted-foreground">
        {t('admin.ai.today', {
          count: saved.photos_today,
          spent: formatNumber(saved.photos_today * saved.photo_price, language),
        })}
      </p>
      <datalist id={listId}>
        {check.data?.models.map((model) => (
          <option key={model} value={model} />
        ))}
      </datalist>
    </Section>
  )
}

function AIResult({ result, models }: { result: AiCheck; models: string[] }) {
  const { t } = useTranslation()
  if (result.problem) return <Problem text={result.problem} />
  const missing = models.filter((model) => !result.models.includes(model))
  if (missing.length) {
    return <Problem text={t('admin.ai.missing', { models: missing.join(', ') })} />
  }
  return <Fine text={t('admin.ai.works', { count: result.models.length })} />
}

function EmailForm({ saved }: { saved: EmailSettingsInfo }) {
  const { t } = useTranslation()
  const [form, setForm] = useState({
    host: saved.host ?? '',
    port: String(saved.port),
    user: saved.user ?? '',
    from_address: saved.from_address,
  })
  const [tls, setTls] = useState(saved.tls)
  const [password, setPassword] = useState('')
  const [removePassword, setRemovePassword] = useState(false)
  const body = (): EmailSettingsChange => ({
    host: form.host || null,
    port: Number(form.port),
    tls,
    user: form.user || null,
    from_address: form.from_address,
    password: secret(password, removePassword),
  })
  const save = useMutation({ mutationFn: () => api.saveEmailSettings(body()) })
  const check = useMutation({ mutationFn: () => api.checkEmailSettings(body()) })
  const field = (name: keyof typeof form, label: string, required = false, type = 'text') => (
    <Field id={`email-${name}`} label={label} optional={!required}>
      <Input
        id={`email-${name}`}
        type={type}
        required={required}
        autoComplete="off"
        value={form[name]}
        onChange={(event) => setForm({ ...form, [name]: event.target.value.trim() })}
      />
    </Field>
  )
  return (
    <Section
      group="email"
      title={t('admin.email.title')}
      intro={t('admin.email.intro')}
      changed={saved.changed}
      save={save}
      check={check}
      checked={check.data && <EmailResult result={check.data} />}
    >
      {field('host', t('admin.email.host'))}
      <div className="flex flex-wrap items-end gap-5">
        {field('port', t('admin.email.port'), true, 'number')}
        <Label className="h-10 font-normal">
          <Checkbox checked={tls} onCheckedChange={setTls} />
          {t('admin.email.tls')}
        </Label>
      </div>
      {field('user', t('admin.email.user'))}
      <SecretField
        id="email-password"
        label={t('admin.email.password')}
        isSet={saved.password_set}
        value={password}
        remove={removePassword}
        onChange={setPassword}
        onRemove={setRemovePassword}
      />
      {field('from_address', t('admin.email.from'), true, 'email')}
    </Section>
  )
}

function EmailResult({ result }: { result: EmailCheck }) {
  const { t } = useTranslation()
  if (result.problem) return <Problem text={result.problem} />
  if (!result.sent_to) return <Problem text={t('admin.email.noHost')} />
  return <Fine text={t('admin.email.sent', { email: result.sent_to })} />
}

function TelegramForm({ saved }: { saved: TelegramSettingsInfo }) {
  const { t } = useTranslation()
  const [token, setToken] = useState('')
  const [removeToken, setRemoveToken] = useState(false)
  const body = () => ({ token: secret(token, removeToken) })
  const save = useMutation({ mutationFn: () => api.saveTelegramSettings(body()) })
  const check = useMutation({ mutationFn: () => api.checkTelegramSettings(body()) })
  return (
    <Section
      group="telegram"
      title={t('admin.telegram.title')}
      intro={t('admin.telegram.intro')}
      changed={saved.changed}
      save={save}
      check={check}
      checked={check.data && <TelegramResult result={check.data} />}
    >
      <SecretField
        id="telegram-token"
        label={t('admin.telegram.token')}
        isSet={saved.token_set}
        value={token}
        remove={removeToken}
        onChange={setToken}
        onRemove={setRemoveToken}
      />
    </Section>
  )
}

function TelegramResult({ result }: { result: TelegramCheck }) {
  const { t } = useTranslation()
  if (result.problem) return <Problem text={result.problem} />
  if (!result.bot) return <Problem text={t('admin.telegram.noToken')} />
  return <Fine text={t('admin.telegram.works', { bot: result.bot })} />
}

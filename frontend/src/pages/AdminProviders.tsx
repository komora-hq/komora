import { useMutation, useSuspenseQuery } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '@/api/client'
import { providersQuery } from '@/api/queries'
import type { NewProvider, ProviderInfo } from '@/api/schema'
import { Fine, Problem } from '@/components/CheckResult'
import { ConfirmButton } from '@/components/ConfirmButton'
import { ErrorText } from '@/components/ErrorText'
import { Field } from '@/components/Field'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

type Kind = NewProvider['kind']
const KINDS: Kind[] = ['google', 'microsoft', 'other']

/** Who people can sign in with. */
export function AdminProviders() {
  const { t } = useTranslation()
  const { data } = useSuspenseQuery(providersQuery)
  return (
    <div className="flex max-w-2xl flex-col gap-14">
      <section aria-labelledby="providers" className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <h2 id="providers" className="text-xl font-semibold">
            {t('admin.providers.title')}
          </h2>
          <p className="text-muted-foreground">{t('admin.providers.intro')}</p>
        </div>
        <ul className="divide-y border-y">
          {data.providers.map((provider) => (
            <Provider key={provider.id} provider={provider} />
          ))}
        </ul>
      </section>
      <AddProvider callbackBase={data.callback_base} registration={data.registration} />
    </div>
  )
}

function Provider({ provider }: { provider: ProviderInfo }) {
  const { t } = useTranslation()
  const remove = useMutation({ mutationFn: () => api.removeProvider(provider.id) })
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 py-4">
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <p className="flex flex-wrap items-center gap-2 font-medium">
          {provider.name}
          {provider.from_environment && (
            <Badge variant="secondary">{t('admin.providers.fromEnvironment')}</Badge>
          )}
          {provider.trust_email && (
            <Badge variant="outline">{t('admin.providers.checksEmail')}</Badge>
          )}
        </p>
        <p className="text-sm break-all text-muted-foreground">{provider.issuer}</p>
        <p className="text-sm break-all text-muted-foreground">
          {t('admin.providers.redirect')} {provider.callback_url}
        </p>
      </div>
      {!provider.from_environment && (
        <ConfirmButton
          variant="outline"
          label={t('admin.providers.remove')}
          title={t('admin.providers.removeTitle', { name: provider.name })}
          text={t('admin.providers.removeText')}
          action={remove}
        />
      )}
    </li>
  )
}

function AddProvider({
  callbackBase,
  registration: canRegister,
}: {
  callbackBase: string
  /** Whether people may create accounts on this server at all. */
  registration: boolean
}) {
  const { t } = useTranslation()
  const id = useId()
  const [kind, setKind] = useState<Kind>('google')
  const [form, setForm] = useState({
    tenant: '',
    name: '',
    issuer: '',
    client_id: '',
    client_secret: '',
  })
  const [trustEmail, setTrustEmail] = useState(false)
  const [registration, setRegistration] = useState(false)
  const body = (): NewProvider => ({
    kind,
    tenant: form.tenant || null,
    name: form.name || null,
    issuer: form.issuer || null,
    client_id: form.client_id,
    client_secret: form.client_secret,
    trust_email: trustEmail,
    registration,
  })
  const check = useMutation({ mutationFn: () => api.checkProvider(body()) })
  const add = useMutation({
    mutationFn: () => api.addProvider(body()),
    onSuccess: () => {
      setForm({ tenant: '', name: '', issuer: '', client_id: '', client_secret: '' })
      check.reset()
    },
  })
  const field = (name: keyof typeof form, label: string, hint?: string, type = 'text') => (
    <Field id={`provider-${name}`} label={label} hint={hint}>
      <Input
        id={`provider-${name}`}
        aria-describedby={hint ? `provider-${name}-hint` : undefined}
        type={type}
        required
        autoComplete="off"
        value={form[name]}
        onChange={(event) => setForm({ ...form, [name]: event.target.value.trim() })}
      />
    </Field>
  )
  const redirect = kind === 'other' ? check.data?.callback_url : callbackBase + kind
  return (
    <section aria-labelledby={id} className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <h2 id={id} className="text-xl font-semibold">
          {t('admin.providers.add')}
        </h2>
        <p className="text-muted-foreground">{t('admin.providers.addIntro')}</p>
      </div>
      <form
        className="flex flex-col gap-5"
        onSubmit={(event) => {
          event.preventDefault()
          add.mutate()
        }}
      >
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-sm font-medium">{t('admin.providers.kind')}</legend>
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            {KINDS.map((option) => (
              <Label key={option} className="font-normal">
                <input
                  type="radio"
                  name="kind"
                  className="size-4 accent-primary"
                  checked={kind === option}
                  onChange={() => {
                    setKind(option)
                    check.reset()
                  }}
                />
                {t(`admin.providers.kinds.${option}`)}
              </Label>
            ))}
          </div>
        </fieldset>
        <p className="text-sm text-muted-foreground">{t(`admin.providers.how.${kind}`)}</p>
        {redirect && (
          <p className="text-sm">
            {t('admin.providers.redirectToGive')}{' '}
            <code className="rounded bg-muted px-1.5 py-0.5 break-all">{redirect}</code>
          </p>
        )}
        {kind === 'microsoft' &&
          field('tenant', t('admin.providers.tenant'), t('admin.providers.tenantHint'))}
        {kind === 'other' &&
          field('name', t('admin.providers.name'), t('admin.providers.nameHint'))}
        {kind === 'other' &&
          field('issuer', t('admin.providers.issuer'), t('admin.providers.issuerHint'), 'url')}
        {field('client_id', t('admin.providers.clientId'))}
        {field('client_secret', t('admin.providers.clientSecret'), undefined, 'password')}
        {kind !== 'google' && (
          <Label className="items-start font-normal">
            <Checkbox checked={trustEmail} onCheckedChange={setTrustEmail} />
            <span className="flex flex-col gap-1">
              {t('admin.providers.trustEmail')}
              <span className="text-sm text-muted-foreground">
                {t('admin.providers.trustEmailHint')}
              </span>
            </span>
          </Label>
        )}
        {kind === 'other' && canRegister && (
          <Label className="font-normal">
            <Checkbox checked={registration} onCheckedChange={setRegistration} />
            {t('admin.providers.registration')}
          </Label>
        )}
        {check.data &&
          (check.data.problem ? (
            <Problem text={check.data.problem} />
          ) : (
            <Fine text={t('admin.providers.works', { issuer: check.data.issuer })} />
          ))}
        <ErrorText error={add.error ?? check.error} />
        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={add.isPending}>
            {t('admin.providers.addButton')}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={check.isPending}
            onClick={() => check.mutate()}
          >
            {t('admin.providers.check')}
          </Button>
        </div>
      </form>
    </section>
  )
}

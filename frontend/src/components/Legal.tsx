import { type ReactNode, useEffect } from 'react'
import { Trans, useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useSession } from '@/api/queries'
import type { Site } from '@/api/schema'
import { formatDate, useLanguage } from '@/i18n'
import { PageHead } from './PageHead'

/** When the privacy policy or the terms of use last changed. Change it together with them. */
const UPDATED = '2026-12-29'

type Page = 'privacy' | 'terms'

/** The operator's own page, if they have one, or Komora's. */
const addressOf = (site: Site, page: Page) =>
  (page === 'privacy' ? site.privacy_url : site.terms_url) ?? `/${page}`

/** A link to the privacy policy or the terms of use, wherever they are. */
export function LegalLink({ page, children }: { page: Page; children?: ReactNode }) {
  const address = addressOf(useSession().site, page)
  return address.startsWith('/') ? (
    <Link to={address}>{children}</Link>
  ) : (
    <a href={address} target="_blank" rel="noreferrer">
      {children}
    </a>
  )
}

/** The sentence under the sign-in buttons. */
export function Agreement() {
  return (
    <p className="max-w-md text-sm text-muted-foreground [&_a]:underline [&_a]:underline-offset-4">
      <Trans
        i18nKey="legal.agree"
        components={{ terms: <LegalLink page="terms" />, privacy: <LegalLink page="privacy" /> }}
      />
    </p>
  )
}

/** A text with the contact address in it, as a link that opens an email. */
export function WithEmail({
  i18nKey,
  email,
}: {
  i18nKey: 'legal.write' | 'privacy.who.contact' | 'privacy.rights.ask'
  email: string
}) {
  return (
    <p>
      <Trans
        i18nKey={i18nKey}
        values={{ email }}
        components={{ mail: <a href={`mailto:${email}`} /> }}
      />
    </p>
  )
}

/** The privacy policy or the terms of use, unless the operator has their own: then go there. */
export function LegalPage({ page, children }: { page: Page; children: ReactNode }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const { user, site } = useSession()
  const address = addressOf(site, page)
  const elsewhere = !address.startsWith('/')
  useEffect(() => {
    if (elsewhere) window.location.replace(address)
  }, [address, elsewhere])
  if (elsewhere) return null
  const updated = formatDate(UPDATED, language, { dateStyle: 'long', timeZone: 'UTC' })
  return (
    <article className="flex max-w-2xl flex-col gap-10 leading-relaxed [&_a]:underline [&_a]:underline-offset-4">
      <div className="flex flex-col gap-2">
        <PageHead title={t(`legal.${page}`)} />
        <p className="text-muted-foreground">{t('legal.updated', { date: updated })}</p>
      </div>
      {user?.admin && !(site.operator && site.contact_email) && (
        <p role="note" className="rounded-xl bg-muted p-4">
          {t('legal.missing')}
        </p>
      )}
      {children}
    </article>
  )
}

export function LegalSection({
  id,
  title,
  children,
}: {
  id: string
  title: string
  children: ReactNode
}) {
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-xl font-semibold">
        {title}
      </h2>
      {children}
    </section>
  )
}

export function Points({ children }: { children: ReactNode }) {
  return <ul className="flex list-disc flex-col gap-2 pl-5">{children}</ul>
}

/** Who "we" are, and how to reach them. */
export function Operator() {
  const { t } = useTranslation()
  const { site } = useSession()
  return (
    <>
      <p>
        {site.operator ? t('legal.we', { operator: site.operator }) : t('legal.weSomeone')}
        {site.operator_address && ` ${t('legal.address', { address: site.operator_address })}`}
      </p>
      {site.contact_email && <WithEmail i18nKey="legal.write" email={site.contact_email} />}
    </>
  )
}

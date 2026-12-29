import { useTranslation } from 'react-i18next'
import { useSession } from '@/api/queries'
import { SOURCE } from '@/source'
import { LegalLink } from './Legal'

/** Who runs this site, its rules, and how to reach them. */
export function Footer({ className }: { className?: string }) {
  const { t } = useTranslation()
  const { site } = useSession()
  return (
    <footer
      className={`flex flex-col gap-3 border-t pt-6 text-sm text-muted-foreground sm:flex-row sm:items-center sm:justify-between ${className ?? ''}`}
    >
      {site.operator && <p>{t('legal.runBy', { operator: site.operator })}</p>}
      <nav
        aria-label={t('legal.links')}
        className="[&_a]:hover:text-foreground [&_a]:hover:underline"
      >
        <ul className="flex flex-wrap gap-x-5 gap-y-2">
          <li>
            <LegalLink page="privacy">{t('legal.privacy')}</LegalLink>
          </li>
          <li>
            <LegalLink page="terms">{t('legal.terms')}</LegalLink>
          </li>
          {site.contact_email && (
            <li>
              <a href={`mailto:${site.contact_email}`}>{t('legal.contact')}</a>
            </li>
          )}
          <li>
            <a href={SOURCE} target="_blank" rel="noreferrer">
              {t('legal.source')}
            </a>
          </li>
        </ul>
      </nav>
    </footer>
  )
}

import { useTranslation } from 'react-i18next'
import { useSession } from '@/api/queries'
import { LegalPage, LegalSection, Points, WithEmail } from '@/components/Legal'
import { formatList, useLanguage } from '@/i18n'

const DATA = [
  'account',
  'contacts',
  'things',
  'loans',
  'communities',
  'notifications',
  'choices',
  'telegram',
  'technical',
] as const

/** Komora's privacy policy, filled in with what this site uses. */
export function Privacy() {
  const { t } = useTranslation()
  const { site, providers, photo_suggestions: photos } = useSession()
  const values = {
    site: window.location.host,
    operator: site.operator ?? '',
    providers: formatList(
      providers.map(({ name }) => name),
      useLanguage(),
    ),
    hosting: site.hosting ?? '',
  }
  const ai = site.ai_search || site.ai_text || photos
  return (
    <LegalPage page="privacy">
      <p>{t('privacy.intro', values)}</p>

      <LegalSection id="who" title={t('privacy.who.title')}>
        <p>
          {site.operator ? t('privacy.who.operator', values) : t('privacy.who.someone')}
          {site.operator_address && ` ${t('legal.address', { address: site.operator_address })}`}
        </p>
        {site.contact_email && (
          <WithEmail i18nKey="privacy.who.contact" email={site.contact_email} />
        )}
        <p>{t('privacy.who.software')}</p>
      </LegalSection>

      <LegalSection id="data" title={t('privacy.data.title')}>
        <Points>
          {DATA.filter((kind) => kind !== 'telegram' || site.telegram).map((kind) => (
            <li key={kind}>
              <strong className="font-semibold">{t(`privacy.data.${kind}.name`)}</strong>{' '}
              {t(`privacy.data.${kind}.text`, values)}
            </li>
          ))}
        </Points>
        <p>{t('privacy.data.none')}</p>
      </LegalSection>

      <LegalSection id="grounds" title={t('privacy.grounds.title')}>
        <Points>
          <li>{t('privacy.grounds.contract')}</li>
          <li>{t('privacy.grounds.consent')}</li>
          <li>{t('privacy.grounds.interest')}</li>
          <li>{t('privacy.grounds.law')}</li>
        </Points>
      </LegalSection>

      {ai && (
        <LegalSection id="ai" title={t('privacy.ai.title')}>
          {site.ai_search && <p>{t('privacy.ai.search')}</p>}
          {site.ai_text && <p>{t('privacy.ai.text')}</p>}
          {photos && <p>{t('privacy.ai.photos')}</p>}
          <p>{t('privacy.ai.who')}</p>
        </LegalSection>
      )}

      <LegalSection id="recipients" title={t('privacy.recipients.title')}>
        <Points>
          <li>{t('privacy.recipients.members')}</li>
          <li>{t('privacy.recipients.provider', values)}</li>
          {site.hosting && <li>{t('privacy.recipients.hosting', values)}</li>}
          {site.emails && <li>{t('privacy.recipients.emails')}</li>}
          {site.telegram && <li>{t('privacy.recipients.telegram')}</li>}
          {ai && <li>{t('privacy.recipients.ai')}</li>}
          <li>{t('privacy.recipients.authorities')}</li>
        </Points>
        <p>{t('privacy.recipients.abroad')}</p>
      </LegalSection>

      <LegalSection id="cookies" title={t('privacy.cookies.title')}>
        <p>{t('privacy.cookies.text')}</p>
      </LegalSection>

      <LegalSection id="keeping" title={t('privacy.keeping.title')}>
        <Points>
          <li>{t('privacy.keeping.account')}</li>
          <li>{t('privacy.keeping.things')}</li>
          <li>{t('privacy.keeping.unsaved')}</li>
          <li>{t('privacy.keeping.notifications')}</li>
          <li>{t('privacy.keeping.sessions', { count: site.session_days })}</li>
          <li>{t('privacy.keeping.leaving')}</li>
          <li>{t('privacy.keeping.deleting')}</li>
        </Points>
      </LegalSection>

      <LegalSection id="rights" title={t('privacy.rights.title')}>
        <p>{t('privacy.rights.list')}</p>
        <p>{t('privacy.rights.yourself')}</p>
        {site.contact_email && (
          <WithEmail i18nKey="privacy.rights.ask" email={site.contact_email} />
        )}
        <p>{t('privacy.rights.complain')}</p>
      </LegalSection>

      {(['security', 'children', 'changes'] as const).map((part) => (
        <LegalSection key={part} id={part} title={t(`privacy.${part}.title`)}>
          <p>{t(`privacy.${part}.text`)}</p>
        </LegalSection>
      ))}
    </LegalPage>
  )
}

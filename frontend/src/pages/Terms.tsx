import { useTranslation } from 'react-i18next'
import { LegalPage, LegalSection, Operator, Points } from '@/components/Legal'

/** Each part of the terms, and the points in it, in order. */
const PARTS = [
  ['account', ['terms.account.age', 'terms.account.name', 'terms.account.safe']],
  [
    'lending',
    [
      'terms.lending.between',
      'terms.lending.own',
      'terms.lending.care',
      'terms.lending.damage',
      'terms.lending.check',
    ],
  ],
  ['content', ['terms.content.yours', 'terms.content.allowed']],
  [
    'rules',
    [
      'terms.rules.things',
      'terms.rules.selling',
      'terms.rules.behaviour',
      'terms.rules.privacy',
      'terms.rules.attacks',
    ],
  ],
  ['communities', ['terms.communities.owners', 'terms.communities.invites']],
  ['ending', ['terms.ending.you', 'terms.ending.us']],
  ['liability', ['terms.liability.free', 'terms.liability.limit']],
  ['law', ['terms.law.text']],
  ['changes', ['terms.changes.text']],
] as const

/** Komora's terms of use. */
export function Terms() {
  const { t } = useTranslation()
  return (
    <LegalPage page="terms">
      <div className="flex flex-col gap-3">
        <p>{t('terms.intro', { site: window.location.host })}</p>
        <Operator />
      </div>
      {PARTS.map(([part, points]) => (
        <LegalSection key={part} id={part} title={t(`terms.${part}.title`)}>
          {points.length === 1 ? (
            <p>{t(points[0])}</p>
          ) : (
            <Points>
              {points.map((point) => (
                <li key={point}>{t(point)}</li>
              ))}
            </Points>
          )}
        </LegalSection>
      ))}
      <LegalSection id="contact" title={t('terms.contact.title')}>
        <Operator />
      </LegalSection>
    </LegalPage>
  )
}

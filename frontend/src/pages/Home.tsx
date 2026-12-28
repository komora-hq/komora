import {
  ArrowRightIcon,
  BellIcon,
  BuildingIcon,
  BriefcaseIcon,
  CameraIcon,
  CodeIcon,
  GraduationCapIcon,
  type LucideIcon,
  MegaphoneIcon,
  NetworkIcon,
  PhoneIcon,
  SearchIcon,
  TentIcon,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useSession } from '@/api/queries'
import { ButtonLink } from '@/components/ButtonLink'
import { Shelves } from '@/components/Shelves'
import { SignInButtons } from '@/components/SignInButtons'

const SOURCE = 'https://github.com/komora-hq/komora'

const STEPS = ['add', 'find', 'borrow'] as const

const FEATURES = [
  ['search', SearchIcon],
  ['photos', CameraIcon],
  ['requests', MegaphoneIcon],
  ['help', GraduationCapIcon],
  ['contacts', PhoneIcon],
  ['reminders', BellIcon],
] as const

const GROUPS = [
  ['building', BuildingIcon],
  ['office', BriefcaseIcon],
  ['club', TentIcon],
  ['companies', NetworkIcon],
] as const

/** What Komora is, for everyone. The logo leads here. */
export function Home() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-24 sm:gap-32">
      <title>{`${t('name')} · ${t('tagline')}`}</title>
      <div className="grid items-center gap-12 md:grid-cols-[1fr_minmax(0,26rem)] md:gap-16">
        <div className="flex flex-col gap-6">
          <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
            {t('tagline')}
          </h1>
          <p className="max-w-md text-lg text-muted-foreground">{t('landing.intro')}</p>
          <Start />
        </div>
        <Shelves />
      </div>

      <Section id="how" title={t('landing.how')}>
        <ol className="grid gap-8 lg:grid-cols-3">
          {STEPS.map((step, index) => (
            <li key={step} className="flex flex-col gap-3">
              <h3 className="flex items-center gap-3 text-lg font-semibold">
                <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary text-base text-primary-foreground">
                  {index + 1}
                </span>
                {t(`landing.steps.${step}.title`)}
              </h3>
              <p className="text-muted-foreground">{t(`landing.steps.${step}.text`)}</p>
            </li>
          ))}
        </ol>
      </Section>

      <Section id="features" title={t('landing.features')} note={t('landing.ai')}>
        <Cards
          cards={FEATURES.map(([key, icon]) => ({
            key,
            icon,
            title: t(`landing.feature.${key}.title`),
            text: t(`landing.feature.${key}.text`),
          }))}
        />
      </Section>

      <Section id="groups" title={t('landing.groups')} intro={t('landing.groupsIntro')}>
        <Cards
          columns="sm:grid-cols-2"
          cards={GROUPS.map(([key, icon]) => ({
            key,
            icon,
            title: t(`landing.group.${key}.title`),
            text: t(`landing.group.${key}.text`),
          }))}
        />
      </Section>

      <section
        aria-labelledby="open"
        className="flex flex-col items-start gap-4 rounded-2xl bg-muted p-6 sm:p-10"
      >
        <h2 id="open" className="flex items-center gap-3 text-2xl font-semibold tracking-tight">
          <CodeIcon aria-hidden className="size-8 shrink-0 text-primary" />
          {t('landing.open')}
        </h2>
        <p className="max-w-2xl text-muted-foreground">{t('landing.openText')}</p>
        <a
          href={SOURCE}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-2 font-medium underline underline-offset-4"
        >
          {t('landing.source')}
          <ArrowRightIcon aria-hidden className="size-4" />
        </a>
      </section>

      <section aria-labelledby="start" className="flex flex-col gap-6">
        <h2 id="start" className="text-3xl font-semibold tracking-tight text-balance">
          {t('landing.start')}
        </h2>
        <Start />
      </section>
    </div>
  )
}

/** Signing in, or for people who are signed in already, their communities. */
function Start() {
  const { t } = useTranslation()
  const { user } = useSession()
  return user ? (
    <ButtonLink to="/communities" size="lg" className="self-start">
      {t('landing.openCommunities')}
      <ArrowRightIcon data-icon="inline-end" />
    </ButtonLink>
  ) : (
    <SignInButtons returnTo="/communities" />
  )
}

function Section({
  id,
  title,
  intro,
  note,
  children,
}: {
  id: string
  title: string
  intro?: string
  note?: string
  children: ReactNode
}) {
  return (
    <section aria-labelledby={id} className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        <h2 id={id} className="text-3xl font-semibold tracking-tight text-balance">
          {title}
        </h2>
        {intro && <p className="max-w-2xl text-lg text-muted-foreground">{intro}</p>}
      </div>
      {children}
      {note && <p className="text-sm text-muted-foreground">{note}</p>}
    </section>
  )
}

type Card = { key: string; icon: LucideIcon; title: string; text: string }

function Cards({
  cards,
  columns = 'sm:grid-cols-2 lg:grid-cols-3',
}: {
  cards: Card[]
  columns?: string
}) {
  return (
    <ul className={`grid gap-4 ${columns}`}>
      {cards.map(({ key, icon: Icon, title, text }) => (
        <li key={key} className="flex flex-col gap-3 rounded-2xl border bg-card p-6">
          <h3 className="flex items-center gap-3 text-lg font-semibold">
            <Icon aria-hidden strokeWidth={1.6} className="size-7 shrink-0 text-primary" />
            {title}
          </h3>
          <p className="text-muted-foreground">{text}</p>
        </li>
      ))}
    </ul>
  )
}

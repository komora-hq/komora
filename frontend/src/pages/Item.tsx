import { useMutation, useSuspenseQueries } from '@tanstack/react-query'
import { SparklesIcon } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { api, photoUrl } from '@/api/client'
import { itemQuery, loansQuery, useSession } from '@/api/queries'
import type { Dates, ItemDetail, ItemSuggestion } from '@/api/schema'
import { useCategories } from '@/categories'
import { ButtonLink } from '@/components/ButtonLink'
import { ConfirmButton } from '@/components/ConfirmButton'
import { ContactLinks, ContactsForm } from '@/components/Contacts'
import { hasContacts } from '@/contacts'
import { DaysPicker } from '@/components/DaysPicker'
import { ErrorText } from '@/components/ErrorText'
import { Field } from '@/components/Field'
import { LoanRow } from '@/components/LoanRow'
import { PersonLine } from '@/components/PersonLine'
import { Picture } from '@/components/Picture'
import { ReportDialog } from '@/components/ReportDialog'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { formatDay, formatDays, useLanguage } from '@/i18n'

export function Item() {
  const { t } = useTranslation()
  const id = useParams().id!
  const [{ data: item }, { data: loans }] = useSuspenseQueries({
    queries: [itemQuery(id), loansQuery],
  })
  const category = useCategories().find((other) => other.id === item.category_id)
  const myLoans = loans.filter(
    (loan) => loan.item.id === id && ['requested', 'accepted'].includes(loan.status),
  )
  return (
    <div className="grid items-start gap-8 md:grid-cols-2 md:gap-12">
      <title>{`${item.title} · ${t('name')}`}</title>
      <Photos item={item} />
      <div className="flex min-w-0 flex-col gap-8">
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <h1 className="text-3xl font-semibold tracking-tight text-balance break-words">
              {item.title}
            </h1>
            {category?.kind !== 'help' && <Availability item={item} />}
          </div>
          {item.description && (
            <p className="break-words whitespace-pre-wrap">{item.description}</p>
          )}
          <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
            <span>{category?.name}</span>
            {item.communities.map(({ slug, name }) => (
              <Link key={slug} to={`/c/${slug}`} className="underline underline-offset-4">
                {name}
              </Link>
            ))}
            {item.mine && !item.communities.length && <span>{t('item.private')}</span>}
          </p>
          {!item.mine && (
            <div className="flex flex-col gap-3">
              <PersonLine name={item.owner.name}>{t('item.shares')}</PersonLine>
              <ContactLinks contacts={item.contacts} />
            </div>
          )}
          {item.suggestion && <ByAI suggestion={item.suggestion} />}
        </div>
        {myLoans.length > 0 && (
          <section aria-labelledby="loans" className="flex flex-col gap-2">
            <h2 id="loans" className="text-xl font-semibold">
              {t('item.loans')}
            </h2>
            <ul>
              {myLoans.map((loan) => (
                <LoanRow key={loan.id} loan={loan} withItem={false} />
              ))}
            </ul>
          </section>
        )}
        {item.mine ? (
          <OwnerButtons item={item} />
        ) : category?.kind === 'help' ? (
          <p className="rounded-lg bg-muted p-4">{t('item.help', { name: item.owner.name })}</p>
        ) : (
          <Borrow item={item} />
        )}
      </div>
    </div>
  )
}

/** Reminds the owner that the AI wrote this, and lets them report its mistakes. */
function ByAI({ suggestion }: { suggestion: ItemSuggestion }) {
  const { t } = useTranslation()
  const [isReporting, setIsReporting] = useState(false)
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
      <span className="flex items-center gap-1.5">
        <SparklesIcon aria-hidden className="size-4 shrink-0" />
        {t('item.byAI')}
      </span>
      <Button
        variant="link"
        className="h-auto p-0 aria-disabled:pointer-events-none aria-disabled:text-muted-foreground"
        disabled={suggestion.reported}
        focusableWhenDisabled
        onClick={() => setIsReporting(true)}
      >
        {suggestion.reported ? t('item.reported') : t('report.open')}
      </Button>
      <ReportDialog suggestion={suggestion} open={isReporting} onOpenChange={setIsReporting} />
    </div>
  )
}

function Photos({ item }: { item: ItemDetail }) {
  const { t } = useTranslation()
  const [shown, setShown] = useState(0)
  const photo = item.photos[shown] ?? item.photos[0]
  const name = (number: number) => t('item.photo', { title: item.title, number })
  if (!photo) {
    return (
      <div className="flex justify-center border-b-[5px] border-primary pt-6">
        <Picture thing={item} className="size-52" />
      </div>
    )
  }
  return (
    <div className="flex flex-col gap-3">
      <img
        src={photoUrl(photo, 'large')}
        width={photo.width}
        height={photo.height}
        alt={name(item.photos.indexOf(photo) + 1)}
        className="max-h-[70dvh] w-full rounded-xl bg-muted object-contain"
      />
      {item.photos.length > 1 && (
        <div className="flex flex-wrap gap-2">
          {item.photos.map((other, index) => (
            <button
              key={other.id}
              type="button"
              aria-label={name(index + 1)}
              aria-current={other === photo}
              className="rounded-lg border-2 border-transparent aria-[current=true]:border-primary"
              onClick={() => setShown(index)}
            >
              <img
                src={photoUrl(other, 'small')}
                alt=""
                className="size-16 rounded-md object-cover"
              />
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function Availability({ item }: { item: ItemDetail }) {
  const { t } = useTranslation()
  const language = useLanguage()
  if (!item.taken) return <p className="text-lg text-muted-foreground">{t('item.free')}</p>
  return (
    <p className="text-lg text-muted-foreground">
      {item.back_on
        ? t('item.outUntil', { date: formatDay(item.back_on, language) })
        : t('item.late')}
    </p>
  )
}

function Borrow({ item }: { item: ItemDetail }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const [days, setDays] = useState<Dates>()
  const [note, setNote] = useState('')
  const ask = useMutation({
    mutationFn: (dates: Dates) => api.askToBorrow(item.id, { ...dates, note }),
    onSuccess: ({ id }) => navigate(`/loans/${id}`),
  })
  const { contacts } = useSession().user!
  const until = item.kept && formatDay(item.kept.until, language)
  if (until && !item.kept?.for_me) {
    return <p className="rounded-lg bg-muted p-4">{t('item.keptForOther', { date: until })}</p>
  }
  if (!hasContacts(contacts)) {
    return (
      <section aria-labelledby="borrow" className="flex flex-col gap-2 rounded-xl bg-muted p-5">
        <h2 id="borrow" className="text-xl font-semibold">
          {t('item.borrow')}
        </h2>
        <ContactsForm contacts={contacts} intro={t('contacts.before')} />
      </section>
    )
  }
  return (
    <form
      aria-labelledby="borrow"
      className="flex flex-col gap-5"
      onSubmit={(event) => {
        event.preventDefault()
        if (days) ask.mutate(days)
      }}
    >
      <div className="flex flex-col gap-1">
        <h2 id="borrow" className="text-xl font-semibold">
          {t('item.borrow')}
        </h2>
        {until && <p>{t('item.keptForYou', { date: until })}</p>}
        <p className="text-muted-foreground">{t('item.pickDays')}</p>
      </div>
      <DaysPicker booked={item.booked} onChange={setDays} />
      <Field id="note" label={t('item.note')} optional>
        <Textarea
          id="note"
          maxLength={2000}
          placeholder={t('item.noteExample')}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </Field>
      <ErrorText error={ask.error} />
      <Button type="submit" size="lg" className="self-start" disabled={!days || ask.isPending}>
        {days
          ? t('item.askFor', { days: formatDays(days.starts_on, days.ends_on, language) })
          : t('item.ask')}
      </Button>
    </form>
  )
}

function OwnerButtons({ item }: { item: ItemDetail }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const remove = useMutation({
    mutationFn: () => api.deleteItem(item.id),
    onSuccess: () => navigate('/items', { replace: true }),
  })
  return (
    <div className="flex flex-wrap gap-3">
      <ButtonLink to={`/items/${item.id}/edit`} variant="outline">
        {t('item.edit')}
      </ButtonLink>
      <ConfirmButton
        variant="destructive"
        label={t('item.delete')}
        title={t('item.deleteTitle')}
        text={t('item.deleteText')}
        action={remove}
      />
    </div>
  )
}

import { useMutation, useSuspenseQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { api, type LoanAction } from '@/api/client'
import { loanQuery } from '@/api/queries'
import type { LoanDetail } from '@/api/schema'
import { useMarkRead } from '@/api/useMarkRead'
import { ConfirmButton } from '@/components/ConfirmButton'
import { ErrorText } from '@/components/ErrorText'
import { LoanStatusBadge } from '@/components/LoanRow'
import { Picture } from '@/components/Picture'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { isLate, today } from '@/days'
import { formatDate, formatDay, formatDays, useLanguage } from '@/i18n'

export function Loan() {
  const { t } = useTranslation()
  const language = useLanguage()
  const id = useParams().id!
  const { data: loan } = useSuspenseQuery(loanQuery(id))
  useMarkRead('loan_id', id)
  return (
    <div className="flex max-w-2xl flex-col gap-8">
      <title>{`${loan.item.title} · ${t('name')}`}</title>
      <div className="flex items-center gap-5">
        <Picture thing={loan.item} className="size-20 shrink-0 rounded-lg sm:size-24" />
        <div className="flex min-w-0 flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight text-balance break-words sm:text-3xl">
            <Link to={`/items/${loan.item.id}`} className="hover:underline">
              {loan.item.title}
            </Link>
          </h1>
          <p className="text-muted-foreground">
            {loan.i_lend
              ? t('loans.youLend', { name: loan.borrower.name })
              : t('loans.youBorrow', { name: loan.lender.name })}
          </p>
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-lg">
            {formatDays(loan.starts_on, loan.ends_on, language)}
            <LoanStatusBadge loan={loan} />
          </p>
        </div>
      </div>
      <NextStep loan={loan} />
      <Messages loan={loan} />
    </div>
  )
}

/** What there is to do or to wait for. */
function NextStep({ loan }: { loan: LoanDetail }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const useAction = (action: LoanAction) =>
    useMutation({ mutationFn: () => api.changeLoan(loan.id, action) })
  const accept = useAction('accept')
  const decline = useAction('decline')
  const cancel = useAction('cancel')
  const giveBack = useAction('return')
  const isRequest = loan.status === 'requested'
  if (!isRequest && loan.status !== 'accepted') return null

  const { name } = loan.i_lend ? loan.borrower : loan.lender
  const hasStarted = loan.starts_on <= today()
  const texts = isRequest
    ? loan.i_lend
      ? [
          t('loan.asked', { name }),
          loan.also_asked > 0 && t('loan.alsoAsked', { count: loan.also_asked }),
        ]
      : [t('loan.waiting')]
    : [
        isLate(loan)
          ? t('loan.late', { date: formatDay(loan.ends_on, language) })
          : t('loan.agreed'),
        loan.i_lend && t('loan.markWhenBack'),
      ]
  return (
    <div className="flex flex-col gap-4">
      <p>{texts.filter(Boolean).join(' ')}</p>
      <div className="flex flex-wrap gap-3">
        {loan.i_lend && isRequest && (
          <>
            <Button size="lg" disabled={accept.isPending} onClick={() => accept.mutate()}>
              {t('loan.accept')}
            </Button>
            <ConfirmButton
              size="lg"
              variant="outline"
              label={t('loan.decline')}
              title={t('loan.declineTitle')}
              text={t('loan.declineText', { name })}
              action={decline}
            />
          </>
        )}
        {loan.i_lend && !isRequest && hasStarted && (
          <Button size="lg" disabled={giveBack.isPending} onClick={() => giveBack.mutate()}>
            {t('loan.returned')}
          </Button>
        )}
        {!(loan.i_lend && isRequest) && (
          <ConfirmButton
            size="lg"
            variant="outline"
            label={isRequest ? t('loan.takeBack') : t('loan.cancel')}
            title={t('loan.cancelTitle')}
            text={t('loan.cancelText', { name })}
            keep={t('loan.keep')}
            action={cancel}
          />
        )}
      </div>
      <ErrorText error={accept.error ?? giveBack.error} />
    </div>
  )
}

function Messages({ loan }: { loan: LoanDetail }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const [text, setText] = useState('')
  const send = useMutation({
    mutationFn: () => api.sendMessage(loan.id, text),
    onSuccess: () => setText(''),
  })
  const other = loan.i_lend ? loan.borrower : loan.lender
  return (
    <section aria-labelledby="messages" className="flex flex-col gap-4">
      <h2 id="messages" className="text-xl font-semibold">
        {t('loan.messages')}
      </h2>
      {!loan.messages.length && <p className="text-muted-foreground">{t('loan.noMessages')}</p>}
      <div role="log" aria-labelledby="messages">
        <ol className="flex flex-col gap-3">
          {loan.messages.map((message) => (
            <li
              key={message.id}
              className={`flex max-w-[85%] flex-col gap-1 rounded-xl px-4 py-3 ${message.mine ? 'self-end bg-primary/12' : 'self-start bg-muted'}`}
            >
              <span className="text-sm text-muted-foreground">
                {message.mine ? t('loan.you') : other.name}
                {' · '}
                {formatDate(message.created_at, language, {
                  day: 'numeric',
                  month: 'long',
                  hour: '2-digit',
                  minute: '2-digit',
                })}
              </span>
              <span className="break-words whitespace-pre-wrap">{message.text}</span>
            </li>
          ))}
        </ol>
      </div>
      <form
        className="flex flex-col items-start gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          if (text.trim()) send.mutate()
        }}
      >
        <Textarea
          aria-label={t('loan.write')}
          placeholder={t('loan.write')}
          maxLength={2000}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <ErrorText error={send.error} />
        <Button type="submit" disabled={!text.trim() || send.isPending}>
          {t('loan.send')}
        </Button>
      </form>
    </section>
  )
}

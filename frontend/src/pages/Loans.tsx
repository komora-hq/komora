import { useSuspenseQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { loansQuery } from '@/api/queries'
import { LoanRow } from '@/components/LoanRow'
import { PageHead } from '@/components/PageHead'

/** Everything this person lends and borrows, with what needs an answer first. */
export function Loans() {
  const { t } = useTranslation()
  const { data: loans } = useSuspenseQuery(loansQuery)
  const waiting = loans.filter((loan) => loan.i_lend && loan.status === 'requested')
  const current = loans.filter(
    (loan) => loan.status === 'accepted' || (loan.status === 'requested' && !loan.i_lend),
  )
  const past = loans.filter((loan) => !waiting.includes(loan) && !current.includes(loan))
  const groups = [
    { name: 'waiting', loans: waiting },
    { name: 'current', loans: current },
    { name: 'past', loans: past },
  ] as const
  return (
    <div className="flex max-w-2xl flex-col gap-10">
      <PageHead title={t('loans.title')} />
      {!loans.length && <p className="max-w-lg text-muted-foreground">{t('loans.empty')}</p>}
      {groups.map(
        ({ name, loans }) =>
          loans.length > 0 && (
            <section key={name} aria-labelledby={name} className="flex flex-col gap-2">
              <h2 id={name} className="text-xl font-semibold">
                {t(`loans.${name}`)}
              </h2>
              <ul className="divide-y">
                {loans.map((loan) => (
                  <LoanRow key={loan.id} loan={loan} />
                ))}
              </ul>
            </section>
          ),
      )}
    </div>
  )
}

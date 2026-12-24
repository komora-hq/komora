import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { LoanInfo } from '@/api/schema'
import { isLate } from '@/days'
import { formatDays, useLanguage } from '@/i18n'
import { Picture } from './Picture'
import { Badge } from './ui/badge'

export function LoanStatusBadge({ loan }: { loan: Pick<LoanInfo, 'status' | 'ends_on'> }) {
  const { t } = useTranslation()
  if (isLate(loan)) return <Badge variant="destructive">{t('loans.status.late')}</Badge>
  return (
    <Badge variant={loan.status === 'accepted' ? 'default' : 'secondary'}>
      {t(`loans.status.${loan.status}`)}
    </Badge>
  )
}

/** One loan in a list. On the page of the thing itself there is no need to say what it is. */
export function LoanRow({ loan, withItem = true }: { loan: LoanInfo; withItem?: boolean }) {
  const { t } = useTranslation()
  const language = useLanguage()
  return (
    <li>
      <Link
        to={`/loans/${loan.id}`}
        className="-mx-3 flex items-center gap-4 rounded-lg px-3 py-3 hover:bg-muted"
      >
        {withItem && <Picture thing={loan.item} className="size-14 shrink-0 rounded-lg" />}
        <span className="flex min-w-0 flex-1 flex-col">
          {withItem && <span className="truncate font-medium">{loan.item.title}</span>}
          <span className="text-sm text-muted-foreground">
            {loan.i_lend
              ? t('loans.youLend', { name: loan.borrower.name })
              : t('loans.youBorrow', { name: loan.lender.name })}
          </span>
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            {formatDays(loan.starts_on, loan.ends_on, language)}
            <LoanStatusBadge loan={loan} />
          </span>
        </span>
      </Link>
    </li>
  )
}

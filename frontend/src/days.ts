import type { LoanInfo } from './api/schema'

/** The server sends and expects days as 2027-01-05. In the browser they are local midnights. */
export const toDay = (date: Date) =>
  [date.getFullYear(), date.getMonth() + 1, date.getDate()]
    .map((part) => String(part).padStart(2, '0'))
    .join('-')

export function fromDay(day: string) {
  const [year, month, date] = day.split('-').map(Number)
  return new Date(year, month - 1, date)
}

export const today = () => toDay(new Date())

/** Someone has it for longer than they said they would. */
export const isLate = ({ status, ends_on }: Pick<LoanInfo, 'status' | 'ends_on'>) =>
  status === 'accepted' && ends_on < today()

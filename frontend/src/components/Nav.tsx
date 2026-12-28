import { useQuery } from '@tanstack/react-query'
import { BellIcon, HandshakeIcon, type LucideIcon, PackageIcon, UsersIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router'
import { notificationsQuery } from '@/api/queries'
import { useLanguage } from '@/i18n'

/** The main pages: at the bottom of the screen on phones, and at the top on anything wider. */
export function Nav() {
  const { t } = useTranslation()
  const unread = useQuery(notificationsQuery(useLanguage())).data?.unread ?? 0
  return (
    <nav
      aria-label={t('nav.label')}
      className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-4 border-t bg-card pb-[env(safe-area-inset-bottom)] sm:static sm:flex sm:gap-1 sm:border-0 sm:bg-transparent sm:p-0"
    >
      <NavItem
        to="/communities"
        pages={/^\/(communities$|c\/|new$)/}
        icon={UsersIcon}
        label={t('nav.communities')}
      />
      <NavItem to="/loans" pages={/^\/loans/} icon={HandshakeIcon} label={t('nav.loans')} />
      <NavItem
        to="/items"
        pages={/^\/items($|\/new$|\/.*\/edit$)/} // Other pages can be about other people's things.
        icon={PackageIcon}
        label={t('nav.items')}
      />
      <NavItem
        to="/notifications"
        pages={/^\/notifications/}
        icon={BellIcon}
        label={t('nav.notifications')}
        count={unread}
      />
    </nav>
  )
}

function NavItem({
  to,
  pages,
  icon: Icon,
  label,
  count,
}: {
  to: string
  /** Where it is lit up. */
  pages: RegExp
  icon: LucideIcon
  label: string
  /** Given for the bell, which is the only one that shows its icon on wide screens. */
  count?: number
}) {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const isBell = count !== undefined
  return (
    <Link
      to={to}
      aria-current={pathname === to ? 'page' : undefined}
      className={`relative flex min-w-0 flex-col items-center gap-1 rounded-lg px-1 py-2 text-xs font-medium hover:text-foreground sm:flex-row sm:px-3 sm:text-sm sm:hover:bg-muted ${pages.test(pathname) ? 'text-primary' : 'text-muted-foreground'}`}
    >
      <span className={`relative ${isBell ? '' : 'sm:hidden'}`}>
        <Icon aria-hidden className="size-5" />
        {!!count && (
          <span
            aria-hidden
            className="absolute -top-1.5 -right-2 min-w-4.5 rounded-full bg-sun px-1 text-center text-[0.7rem]/4.5 font-semibold text-[oklch(0.25_0.045_265)]"
          >
            {count > 99 ? '99+' : count}
          </span>
        )}
      </span>
      <span className={`max-w-full truncate ${isBell ? 'sm:sr-only' : ''}`}>{label}</span>
      {!!count && <span className="sr-only">({t('nav.new', { count })})</span>}
    </Link>
  )
}

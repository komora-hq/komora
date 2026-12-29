import { Suspense } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet } from 'react-router'
import { useSession } from '@/api/queries'
import { PageHead } from '@/components/PageHead'
import { NotFound } from './ErrorPage'

/** The pages for the people who run this Komora. */
export function Admin() {
  const { t } = useTranslation()
  const { user } = useSession()
  if (!user?.admin) return <NotFound />
  const tabs = [
    { to: '/admin', label: t('admin.settingsTab'), end: true },
    { to: '/admin/sign-in', label: t('admin.signInTab') },
    { to: '/admin/ai', label: t('admin.aiTab') },
    { to: '/admin/usage', label: t('admin.usageTab') },
  ]
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-4">
        <PageHead title={t('admin.title')} />
        <nav aria-label={t('admin.title')} className="flex gap-1 border-b">
          {tabs.map(({ to, label, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className="-mb-px rounded-t-lg border-b-3 border-transparent px-4 py-2.5 font-medium text-muted-foreground hover:text-foreground aria-[current=page]:border-primary aria-[current=page]:text-foreground"
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </div>
      <Suspense>
        <Outlet />
      </Suspense>
    </div>
  )
}

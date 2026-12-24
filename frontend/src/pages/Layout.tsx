import { Suspense } from 'react'
import { Link, Outlet } from 'react-router'
import { useSession } from '@/api/queries'
import { AccountMenu } from '@/components/AccountMenu'
import { LanguageSelect } from '@/components/LanguageSelect'
import { Logo } from '@/components/Logo'
import { Welcome } from './Welcome'

export function Layout() {
  const { user } = useSession()
  return (
    <div className="mx-auto flex min-h-dvh max-w-5xl flex-col px-5 sm:px-8">
      <header className="flex h-18 items-center justify-between">
        <Link to="/" className="rounded-lg">
          <Logo />
        </Link>
        {user ? <AccountMenu user={user} /> : <LanguageSelect />}
      </header>
      <main className="flex flex-1 flex-col pt-6 pb-20 sm:pt-10">
        <Suspense>
          <Outlet />
        </Suspense>
      </main>
    </div>
  )
}

/** Pages for members only. Everyone else is asked to sign in, and comes back to the same page. */
export function MembersOnly() {
  const { user } = useSession()
  return user ? <Outlet /> : <Welcome />
}

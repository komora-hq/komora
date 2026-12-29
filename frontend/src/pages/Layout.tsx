import { Suspense } from 'react'
import { Link, Outlet, ScrollRestoration } from 'react-router'
import { useSession } from '@/api/queries'
import { AccountMenu } from '@/components/AccountMenu'
import { Footer } from '@/components/Footer'
import { LanguageSelect } from '@/components/LanguageSelect'
import { Logo } from '@/components/Logo'
import { Nav } from '@/components/Nav'
import { Welcome } from './Welcome'

export function Layout() {
  const { user } = useSession()
  return (
    <div className="mx-auto flex min-h-dvh max-w-5xl flex-col px-5 sm:px-8">
      <header className="flex h-18 items-center gap-6">
        <Link to="/" className="rounded-lg">
          <Logo />
        </Link>
        <div className="flex flex-1 items-center justify-end gap-2">
          {user ? (
            <>
              <Nav />
              <AccountMenu user={user} />
            </>
          ) : (
            <LanguageSelect />
          )}
        </div>
      </header>
      <main className="flex flex-1 flex-col pt-6 pb-16 sm:pt-10 sm:pb-20">
        <Suspense>
          <Outlet />
        </Suspense>
      </main>
      {/* On phones, the menu of signed-in people covers the bottom of the screen. */}
      <Footer className={user ? 'pb-28 sm:pb-8' : 'pb-8'} />
      <ScrollRestoration />
    </div>
  )
}

/** Pages for members only. Everyone else is asked to sign in, and comes back to the same page. */
export function MembersOnly() {
  const { user } = useSession()
  return user ? <Outlet /> : <Welcome />
}

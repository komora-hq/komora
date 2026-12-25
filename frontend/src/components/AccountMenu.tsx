import { useMutation } from '@tanstack/react-query'
import { LogOutIcon, ServerCogIcon, SettingsIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { api } from '@/api/client'
import type { Person } from '@/api/schema'
import { type Language, languages, setLanguage } from '@/i18n'
import { PersonIcon } from './PersonIcon'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from './ui/dropdown-menu'

export function AccountMenu({ user }: { user: Person }) {
  const { t, i18n } = useTranslation()
  const signOut = useMutation({
    mutationFn: api.signOut,
    // The identity provider signs the person out as well, then sends them back here.
    onSuccess: ({ redirect_to }) => window.location.assign(redirect_to ?? '/'),
  })
  const saveLanguage = useMutation({ mutationFn: api.changePreferences }) // For emails.
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className="rounded-full outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
        <PersonIcon name={user.name} />
        <span className="sr-only">{t('account.menu')}</span>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <div className="px-2 py-2">
          <p className="truncate font-medium">{user.name}</p>
          {user.email && <p className="truncate text-sm text-muted-foreground">{user.email}</p>}
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuLabel>{t('account.language')}</DropdownMenuLabel>
          <DropdownMenuRadioGroup
            value={i18n.language}
            onValueChange={(language: Language) => {
              setLanguage(language)
              saveLanguage.mutate({ language })
            }}
          >
            {Object.entries(languages).map(([code, name]) => (
              <DropdownMenuRadioItem key={code} value={code} lang={code}>
                {name}
              </DropdownMenuRadioItem>
            ))}
          </DropdownMenuRadioGroup>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem render={<Link to="/settings" />}>
          <SettingsIcon />
          {t('account.settings')}
        </DropdownMenuItem>
        {user.admin && (
          <DropdownMenuItem render={<Link to="/admin" />}>
            <ServerCogIcon />
            {t('account.admin')}
          </DropdownMenuItem>
        )}
        <DropdownMenuItem closeOnClick={false} onClick={() => signOut.mutate()}>
          <LogOutIcon />
          {t('account.signOut')}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

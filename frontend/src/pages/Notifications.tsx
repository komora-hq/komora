import { useMutation, useSuspenseQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { api } from '@/api/client'
import { notificationsQuery } from '@/api/queries'
import { PageHead } from '@/components/PageHead'
import { Button } from '@/components/ui/button'
import { formatDate, useLanguage } from '@/i18n'

export function Notifications() {
  const { t } = useTranslation()
  const language = useLanguage()
  const { data } = useSuspenseQuery(notificationsQuery(language))
  const markRead = useMutation({ mutationFn: () => api.markRead({}) })
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <PageHead title={t('notifications.title')}>
        {data.unread > 0 && (
          <Button variant="outline" disabled={markRead.isPending} onClick={() => markRead.mutate()}>
            {t('notifications.markRead')}
          </Button>
        )}
      </PageHead>
      {!data.latest.length && (
        <p className="max-w-lg text-muted-foreground">{t('notifications.empty')}</p>
      )}
      <ul className="divide-y">
        {data.latest.map((notification) => (
          <li key={notification.id}>
            <Link
              to={notification.link}
              className="-mx-3 flex gap-3 rounded-lg px-3 py-4 hover:bg-muted"
            >
              <span
                className={`mt-2 size-2.5 shrink-0 rounded-full ${notification.read ? '' : 'bg-primary'}`}
              >
                {!notification.read && (
                  <span className="sr-only">{t('notifications.unread')}</span>
                )}
              </span>
              <span className="flex min-w-0 flex-col">
                <span className="font-medium break-words">{notification.title}</span>
                <span className="break-words">{notification.text}</span>
                <span className="text-sm text-muted-foreground">
                  {formatDate(notification.created_at, language, {
                    day: 'numeric',
                    month: 'long',
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

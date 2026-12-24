import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { useLanguage } from '@/i18n'
import { api } from './client'
import { notificationsQuery, queryClient } from './queries'

/** Opening the page of a loan or a request marks the notifications about it as read. */
export function useMarkRead(about: 'loan_id' | 'request_id', id: string) {
  const { pathname } = useLocation()
  const { data } = useQuery(notificationsQuery(useLanguage()))
  const hasNews = data?.latest.some((item) => !item.read && item.link === pathname)
  useEffect(() => {
    if (!hasNews) return
    api
      .markRead({ [about]: id })
      .then(() => queryClient.invalidateQueries()) // The page itself may be older than the news.
      .catch(() => {}) // They stay unread, and that is all.
  }, [hasNews, about, id])
}

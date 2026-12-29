import {
  infiniteQueryOptions,
  keepPreviousData,
  MutationCache,
  QueryCache,
  QueryClient,
  queryOptions,
  useSuspenseQuery,
} from '@tanstack/react-query'
import type { Language } from '@/i18n'
import { api, ApiError } from './client'

/** When the server says someone is signed out, ask it again who they are. */
function onError(error: Error) {
  if (error instanceof ApiError && error.code === 'signed_out') {
    void queryClient.invalidateQueries({ queryKey: sessionQuery.queryKey })
  }
}

const isWorthRetrying = (error: Error) => !(error instanceof ApiError) || error.code === 'unexpected'

export const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({
    onError,
    // One change can show up in many places, so load whatever is on the screen again.
    onSuccess: () => queryClient.invalidateQueries(),
  }),
  defaultOptions: {
    queries: { retry: (failures, error) => failures < 2 && isWorthRetrying(error) },
  },
})

export const sessionQuery = queryOptions({ queryKey: ['session'], queryFn: api.session })

export const communitiesQuery = queryOptions({ queryKey: ['communities'], queryFn: api.communities })

export const communityQuery = (slug: string) =>
  queryOptions({ queryKey: ['communities', slug], queryFn: () => api.community(slug) })

export const membersQuery = (slug: string) =>
  queryOptions({ queryKey: ['communities', slug, 'members'], queryFn: () => api.members(slug) })

export const leaderboardQuery = (slug: string) =>
  queryOptions({
    queryKey: ['communities', slug, 'leaderboard'],
    queryFn: () => api.leaderboard(slug),
  })

export const invitesQuery = (slug: string) =>
  queryOptions({ queryKey: ['communities', slug, 'invites'], queryFn: () => api.invites(slug) })

export const inviteQuery = (token: string) =>
  queryOptions({ queryKey: ['invite', token], queryFn: () => api.invite(token) })

export const categoriesQuery = queryOptions({
  queryKey: ['categories'],
  queryFn: api.categories,
  staleTime: 'static',
})

export const suggestionQuery = (title: string, description: string) =>
  queryOptions({
    queryKey: ['suggestion', title, description],
    queryFn: () => api.suggestCategory(title, description),
    staleTime: 'static',
    retry: false,
  })

export const itemSearchQuery = (slug: string, q: string, categories: string[]) =>
  infiniteQueryOptions({
    queryKey: ['communities', slug, 'items', q, categories],
    queryFn: ({ pageParam }) => api.searchItems(slug, q, categories, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((count, page) => count + page.items.length, 0)
      return last.items.length && shown < last.total ? shown : undefined
    },
    placeholderData: keepPreviousData, // Keeps the shelves still while someone is typing.
  })

export const similarItemsQuery = (slug: string, q: string, categories: string[]) =>
  queryOptions({
    queryKey: ['communities', slug, 'similar', q, categories],
    queryFn: () => api.similarItems(slug, q, categories),
    enabled: q.trim().length > 1,
    retry: false,
  })

export const myItemsQuery = queryOptions({ queryKey: ['items'], queryFn: api.myItems })

export const itemQuery = (id: string) =>
  queryOptions({ queryKey: ['items', id], queryFn: () => api.item(id) })

export const loansQuery = queryOptions({ queryKey: ['loans'], queryFn: api.loans })

export const loanQuery = (id: string) =>
  queryOptions({
    queryKey: ['loans', id],
    queryFn: () => api.loan(id),
    refetchInterval: 15_000, // An answer.
  })

export const requestsQuery = (slug: string) =>
  queryOptions({ queryKey: ['communities', slug, 'requests'], queryFn: () => api.requests(slug) })

export const requestQuery = (id: string) =>
  queryOptions({ queryKey: ['requests', id], queryFn: () => api.request(id) })

export const notificationsQuery = (lang: Language) =>
  queryOptions({
    queryKey: ['notifications', lang],
    queryFn: () => api.notifications(lang),
    refetchInterval: 60_000,
  })

export const serverSettingsQuery = queryOptions({
  queryKey: ['admin', 'settings'],
  queryFn: api.serverSettings,
})

export const providersQuery = queryOptions({
  queryKey: ['admin', 'providers'],
  queryFn: api.providers,
})

export const aiAnswersQuery = queryOptions({ queryKey: ['admin', 'ai'], queryFn: api.aiAnswers })

export const usageQuery = queryOptions({ queryKey: ['admin', 'usage'], queryFn: api.usage })

export const useSession = () => useSuspenseQuery(sessionQuery).data

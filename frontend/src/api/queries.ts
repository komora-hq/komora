import {
  MutationCache,
  QueryCache,
  QueryClient,
  queryOptions,
  useSuspenseQuery,
} from '@tanstack/react-query'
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
  mutationCache: new MutationCache({ onError }),
  defaultOptions: {
    queries: { retry: (failures, error) => failures < 2 && isWorthRetrying(error) },
  },
})

export const sessionQuery = queryOptions({ queryKey: ['session'], queryFn: api.session })

export const workspacesQuery = queryOptions({ queryKey: ['workspaces'], queryFn: api.workspaces })

export const workspaceQuery = (slug: string) =>
  queryOptions({ queryKey: ['workspaces', slug], queryFn: () => api.workspace(slug) })

export const membersQuery = (slug: string) =>
  queryOptions({ queryKey: ['workspaces', slug, 'members'], queryFn: () => api.members(slug) })

export const invitesQuery = (slug: string) =>
  queryOptions({ queryKey: ['workspaces', slug, 'invites'], queryFn: () => api.invites(slug) })

export const inviteQuery = (token: string) =>
  queryOptions({ queryKey: ['invite', token], queryFn: () => api.invite(token) })

export const useSession = () => useSuspenseQuery(sessionQuery).data

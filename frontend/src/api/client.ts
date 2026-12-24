import createClient from 'openapi-fetch'
import type { ErrorCode, paths, Problem } from './schema'

/** An error with a code that every translation explains, under "errors". */
export class ApiError extends Error {
  readonly code: ErrorCode | 'unexpected'

  constructor(code: ApiError['code']) {
    super(code)
    this.code = code
  }
}

const client = createClient<paths>()

async function result<T>(
  request: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await request
  if (response.ok) return data as T
  throw new ApiError((error as Partial<Problem> | undefined)?.code ?? 'unexpected')
}

export const api = {
  session: () => result(client.GET('/api/session')),
  signOut: () => result(client.POST('/api/auth/logout')),

  workspaces: () => result(client.GET('/api/workspaces')),
  createWorkspace: (name: string) => result(client.POST('/api/workspaces', { body: { name } })),
  workspace: (slug: string) =>
    result(client.GET('/api/workspaces/{slug}', { params: { path: { slug } } })),
  members: (slug: string) =>
    result(client.GET('/api/workspaces/{slug}/members', { params: { path: { slug } } })),

  invites: (slug: string) =>
    result(client.GET('/api/workspaces/{slug}/invites', { params: { path: { slug } } })),
  createInvite: (slug: string, days: 1 | 7 | 30 | null) =>
    result(
      client.POST('/api/workspaces/{slug}/invites', {
        params: { path: { slug } },
        body: { expires_in_days: days },
      }),
    ),
  turnOffInvite: (slug: string, id: string) =>
    result(
      client.DELETE('/api/workspaces/{slug}/invites/{invite_id}', {
        params: { path: { slug, invite_id: id } },
      }),
    ),
  invite: (token: string) =>
    result(client.GET('/api/invites/{token}', { params: { path: { token } } })),
  acceptInvite: (token: string) =>
    result(client.POST('/api/invites/{token}/accept', { params: { path: { token } } })),
}

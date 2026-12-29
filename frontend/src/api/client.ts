import createClient from 'openapi-fetch'
import type { Language } from '@/i18n'
import type {
  AiSettingsChange,
  EmailSettingsChange,
  ErrorCode,
  ItemFields,
  MistakeReport,
  NewItem,
  NewLoan,
  NewProvider,
  NewRequest,
  paths,
  PhotoInfo,
  PhotosQuestion,
  Plan,
  Preferences,
  Problem,
  Role,
  Seen,
  TelegramSettingsChange,
} from './schema'

/** An error with a code that every translation explains, under "errors". */
export class ApiError extends Error {
  readonly code: ErrorCode | 'unexpected'
  /** At a limit of someone's plan: how much it allows. */
  readonly limit: number | null

  constructor(code: ApiError['code'], limit: number | null = null) {
    super(code)
    this.code = code
    this.limit = limit
  }
}

const client = createClient<paths>()

async function result<T>(
  request: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await request
  if (response.ok) return data as T
  const problem = error as Partial<Problem> | undefined
  throw new ApiError(problem?.code ?? 'unexpected', problem?.limit ?? null)
}

export const api = {
  session: () => result(client.GET('/api/session')),
  signOut: () => result(client.POST('/api/auth/logout')),
  changePreferences: (body: Preferences) => result(client.PATCH('/api/me', { body })),
  connectTelegram: () => result(client.POST('/api/me/telegram')),
  disconnectTelegram: () => result(client.DELETE('/api/me/telegram')),

  communities: () => result(client.GET('/api/communities')),
  createCommunity: (name: string) => result(client.POST('/api/communities', { body: { name } })),
  community: (slug: string) =>
    result(client.GET('/api/communities/{slug}', { params: { path: { slug } } })),
  members: (slug: string) =>
    result(client.GET('/api/communities/{slug}/members', { params: { path: { slug } } })),
  leaderboard: (slug: string) =>
    result(client.GET('/api/communities/{slug}/leaderboard', { params: { path: { slug } } })),
  renameCommunity: (slug: string, name: string) =>
    result(client.PATCH('/api/communities/{slug}', { params: { path: { slug } }, body: { name } })),
  changeRole: (slug: string, userId: string, role: Role) =>
    result(
      client.PATCH('/api/communities/{slug}/members/{user_id}', {
        params: { path: { slug, user_id: userId } },
        body: { role },
      }),
    ),
  removeMember: (slug: string, userId: string) =>
    result(
      client.DELETE('/api/communities/{slug}/members/{user_id}', {
        params: { path: { slug, user_id: userId } },
      }),
    ),
  leaveCommunity: (slug: string) =>
    result(client.POST('/api/communities/{slug}/leave', { params: { path: { slug } } })),

  invites: (slug: string) =>
    result(client.GET('/api/communities/{slug}/invites', { params: { path: { slug } } })),
  createInvite: (slug: string, days: 1 | 7 | 30 | null) =>
    result(
      client.POST('/api/communities/{slug}/invites', {
        params: { path: { slug } },
        body: { expires_in_days: days },
      }),
    ),
  turnOffInvite: (slug: string, id: string) =>
    result(
      client.DELETE('/api/communities/{slug}/invites/{invite_id}', {
        params: { path: { slug, invite_id: id } },
      }),
    ),
  invite: (token: string) =>
    result(client.GET('/api/invites/{token}', { params: { path: { token } } })),
  acceptInvite: (token: string) =>
    result(client.POST('/api/invites/{token}/accept', { params: { path: { token } } })),

  categories: () => result(client.GET('/api/categories')),
  suggestCategory: (title: string, description: string) =>
    result(client.POST('/api/categories/suggestion', { body: { title, description } })),
  searchItems: (slug: string, q: string, category: string[], offset: number) =>
    result(
      client.GET('/api/communities/{slug}/items', {
        params: { path: { slug }, query: { q, category, offset } },
      }),
    ),
  similarItems: (slug: string, q: string, category: string[]) =>
    result(
      client.GET('/api/communities/{slug}/items/similar', {
        params: { path: { slug }, query: { q, category } },
      }),
    ),

  myItems: () => result(client.GET('/api/items')),
  item: (id: string) =>
    result(client.GET('/api/items/{item_id}', { params: { path: { item_id: id } } })),
  createItem: (body: NewItem) => result(client.POST('/api/items', { body })),
  updateItem: (id: string, body: ItemFields) =>
    result(client.PUT('/api/items/{item_id}', { params: { path: { item_id: id } }, body })),
  deleteItem: (id: string) =>
    result(client.DELETE('/api/items/{item_id}', { params: { path: { item_id: id } } })),
  suggestItem: (body: PhotosQuestion) => result(client.POST('/api/items/suggestion', { body })),
  reportMistakes: (id: string, body: MistakeReport) =>
    result(
      client.POST('/api/suggestions/{suggestion_id}/report', {
        params: { path: { suggestion_id: id } },
        body,
      }),
    ),
  uploadPhoto: (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return result<PhotoInfo>(
      client.POST('/api/photos', { body: body as never, bodySerializer: (form) => form }),
    )
  },
  /** Only for photos that are not part of an item yet. */
  deletePhoto: (id: string) =>
    result(client.DELETE('/api/photos/{photo_id}', { params: { path: { photo_id: id } } })),

  loans: () => result(client.GET('/api/loans')),
  loan: (id: string) =>
    result(client.GET('/api/loans/{loan_id}', { params: { path: { loan_id: id } } })),
  askToBorrow: (itemId: string, body: NewLoan) =>
    result(
      client.POST('/api/items/{item_id}/loans', { params: { path: { item_id: itemId } }, body }),
    ),
  changeLoan: (id: string, action: LoanAction) =>
    result(
      client.POST(`/api/loans/{loan_id}/${action}`, { params: { path: { loan_id: id } } }),
    ),

  requests: (slug: string) =>
    result(client.GET('/api/communities/{slug}/requests', { params: { path: { slug } } })),
  createRequest: (slug: string, body: NewRequest) =>
    result(client.POST('/api/communities/{slug}/requests', { params: { path: { slug } }, body })),
  request: (id: string) =>
    result(client.GET('/api/requests/{request_id}', { params: { path: { request_id: id } } })),
  closeRequest: (id: string) =>
    result(
      client.POST('/api/requests/{request_id}/close', { params: { path: { request_id: id } } }),
    ),
  offerItem: (id: string, itemId: string) =>
    result(
      client.POST('/api/requests/{request_id}/offers', {
        params: { path: { request_id: id } },
        body: { item_id: itemId },
      }),
    ),

  serverSettings: () => result(client.GET('/api/admin/settings')),
  saveAISettings: (body: AiSettingsChange) =>
    result(client.PUT('/api/admin/settings/ai', { body })),
  checkAISettings: (body: AiSettingsChange) =>
    result(client.POST('/api/admin/settings/ai/check', { body })),
  saveEmailSettings: (body: EmailSettingsChange) =>
    result(client.PUT('/api/admin/settings/email', { body })),
  checkEmailSettings: (body: EmailSettingsChange) =>
    result(client.POST('/api/admin/settings/email/check', { body })),
  saveTelegramSettings: (body: TelegramSettingsChange) =>
    result(client.PUT('/api/admin/settings/telegram', { body })),
  checkTelegramSettings: (body: TelegramSettingsChange) =>
    result(client.POST('/api/admin/settings/telegram/check', { body })),
  useEnvironment: (group: 'ai' | 'email' | 'telegram') =>
    result(client.DELETE('/api/admin/settings/{group}', { params: { path: { group } } })),
  aiAnswers: () => result(client.GET('/api/admin/ai-answers')),
  usage: () => result(client.GET('/api/admin/usage')),
  changePlan: (slug: string, plan: Plan) =>
    result(
      client.PUT('/api/admin/communities/{slug}/plan', { params: { path: { slug } }, body: { plan } }),
    ),
  blockAI: (userId: string, blocked: boolean) =>
    result(
      client.PUT('/api/admin/people/{user_id}/ai', {
        params: { path: { user_id: userId } },
        body: { blocked },
      }),
    ),
  providers: () => result(client.GET('/api/admin/providers')),
  checkProvider: (body: NewProvider) => result(client.POST('/api/admin/providers/check', { body })),
  addProvider: (body: NewProvider) => result(client.POST('/api/admin/providers', { body })),
  removeProvider: (id: string) =>
    result(
      client.DELETE('/api/admin/providers/{provider_id}', { params: { path: { provider_id: id } } }),
    ),

  notifications: (lang: Language) =>
    result(client.GET('/api/notifications', { params: { query: { lang } } })),
  markRead: (body: Seen) => result(client.POST('/api/notifications/read', { body })),
}

export type LoanAction = 'accept' | 'decline' | 'cancel' | 'return'

export const photoUrl = (photo: PhotoInfo, size: 'small' | 'large') =>
  `/api/photos/${photo.id}/${size}`

export const tenants = {
  A: { name: 'Company Alpha', plan: 'Free', token: 'pw6-test-alpha' },
  B: { name: 'Company Beta', plan: 'Pro', token: 'pw6-test-beta' },
} as const

export type Tenant = keyof typeof tenants

export interface Conversation {
  id: string
  message: string
  response: string
  created_at: string
}

export interface Subscription {
  tenant_id: Tenant
  name: string
  plan: string
  daily_limit: number
  used: number
  in_flight: number
  remaining: number
  resets_at: string
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number) {
    const messages: Record<number, string> = {
      401: 'Сервер отклонил токен тестового аккаунта.',
      404: 'Запись не найдена.',
      422: 'Проверьте данные запроса.',
      429: 'Дневной лимит исчерпан или занят запросами в обработке.',
      502: 'Сервис генерации недоступен. Проверьте Ollama и повторите запрос.',
      503: 'Запрос не удалось завершить. Попробуйте ещё раз.',
    }
    super(messages[status] ?? 'Сервер не смог выполнить запрос.')
    this.status = status
  }
}

async function request<T>(path: string, tenant?: Tenant, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  headers.set('Accept', 'application/json')
  if (tenant) headers.set('Authorization', `Bearer ${tenants[tenant].token}`)

  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...init, headers, cache: 'no-store' })
  } catch (error) {
    if (init?.signal?.aborted) throw error
    throw new Error('Нет соединения с API. Проверьте, запущен ли сервер.', { cause: error })
  }
  if (!response.ok) throw new ApiError(response.status)
  return (response.status === 204 ? undefined : await response.json()) as T
}

export const api = {
  health: (signal: AbortSignal) =>
    request<{ status: string; model: string }>('/health', undefined, { signal }),
  subscription: (tenant: Tenant, signal?: AbortSignal) =>
    request<Subscription>('/subscription', tenant, { signal }),
  history: (tenant: Tenant, signal?: AbortSignal) =>
    request<Conversation[]>('/conversations', tenant, { signal }),
  read: (tenant: Tenant, id: string, signal?: AbortSignal) =>
    request<Conversation>(`/conversations/${encodeURIComponent(id)}`, tenant, { signal }),
  send: (tenant: Tenant, message: string) =>
    request<Conversation>('/chat', tenant, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message }),
    }),
  delete: (tenant: Tenant, id: string) =>
    request<void>(`/conversations/${encodeURIComponent(id)}`, tenant, { method: 'DELETE' }),
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Произошла ошибка. Попробуйте ещё раз.'
}

export class ApiError extends Error {
  constructor(readonly code: string, message: string, readonly status: number, readonly details: unknown) {
    super(message)
  }
}

export async function api<T>(path: string, options: {method?: string, token?: string, body?: unknown, headers?: Record<string, string>} = {}): Promise<T> {
  const headers: Record<string, string> = { ...options.headers }
  if (options.token) headers.Authorization = 'Bearer ' + options.token
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  const r = await fetch('/api/v1' + path, { method: options.method ?? 'GET', headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body) })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new ApiError(data.code ?? 'REQUEST_FAILED', data.message ?? '服务暂时不可用', r.status, data)
  return data as T
}

export function errorText(error: unknown) {
  return error instanceof Error ? error.message : '操作失败，请重试'
}

export const money = (value: number) => '¥' + (value / 100).toLocaleString('zh-CN', { maximumFractionDigits: 2 })

export async function openAuthorizedEventSource(
  kind: 'GUEST' | 'STAFF' | 'KITCHEN',
  streamPath: string,
  token: string,
): Promise<EventSource> {
  const { ticket } = await api<{ ticket: string }>('/auth/sse-ticket?kind=' + encodeURIComponent(kind), {
    method: 'POST',
    token,
  })
  return new EventSource('/api/v1' + streamPath + '?ticket=' + encodeURIComponent(ticket))
}

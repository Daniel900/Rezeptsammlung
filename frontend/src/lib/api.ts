// Small fetch wrapper: sends cookies, echoes the CSRF cookie in a header and turns errors into ApiError.

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string) {
    super(code)
    this.status = status
    this.code = code
  }
}

function csrfToken(): string {
  const m = document.cookie.match(/(?:^|;\s*)rs_csrf=([^;]+)/)
  return m ? decodeURIComponent(m[1]) : ''
}

async function ensureCsrf(): Promise<string> {
  let token = csrfToken()
  if (!token) {
    await fetch('/api/health', { credentials: 'same-origin' })
    token = csrfToken()
  }
  return token
}

type Body = object | FormData | undefined

export async function api<T = unknown>(method: string, path: string, body?: Body): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  let payload: BodyInit | undefined
  if (body instanceof FormData) {
    payload = body
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  if (method !== 'GET') headers['X-CSRF-Token'] = await ensureCsrf()

  let res: Response
  try {
    res = await fetch(path, { method, headers, body: payload, credentials: 'same-origin' })
  } catch {
    throw new ApiError(0, 'network_error')
  }
  if (res.status === 204) return undefined as T
  const isJson = res.headers.get('content-type')?.includes('application/json')
  const data = isJson ? await res.json() : null
  if (!res.ok) {
    let code = `http_${res.status}`
    if (data && typeof data.detail === 'string') code = data.detail
    else if (res.status === 422) code = 'validation_error'
    throw new ApiError(res.status, code)
  }
  return data as T
}

export const get = <T>(path: string) => api<T>('GET', path)
export const post = <T>(path: string, body?: Body) => api<T>('POST', path, body)
export const put = <T>(path: string, body?: Body) => api<T>('PUT', path, body)
export const patch = <T>(path: string, body?: Body) => api<T>('PATCH', path, body)
export const del = <T>(path: string) => api<T>('DELETE', path)

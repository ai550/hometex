export class AuthRequiredError extends Error {
  constructor(message = 'Sign in to continue.') {
    super(message)
    this.name = 'AuthRequiredError'
  }
}

function csrfToken() {
  return document.cookie.split('; ').find(part => part.startsWith('csrftoken='))?.slice('csrftoken='.length) || ''
}

export async function requestJson(url, options = {}) {
  const method = options.method || 'GET'
  const headers = {}
  if (options.body) headers['Content-Type'] = 'application/json'
  if (method !== 'GET') headers['X-CSRFToken'] = csrfToken()
  let response
  try {
    response = await fetch(url, {
      ...options,
      method,
      headers,
      credentials: 'same-origin',
      cache: 'no-store',
    })
  } catch {
    throw new Error('Could not reach the HomeTeX server.')
  }
  const data = await response.json().catch(() => null)
  if (response.status === 401) throw new AuthRequiredError(data?.error)
  if (!response.ok || !data) {
    throw new Error(data?.error || 'Unexpected response from the HomeTeX server.')
  }
  return data
}

export async function getSession() {
  return (await requestJson('/api/auth/session')).user
}

export async function login(username, password) {
  return (await requestJson('/api/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) })).user
}

export async function logout() {
  await requestJson('/api/auth/logout', { method: 'POST' })
}

export function pdfObjectUrl(encoded) {
  const binary = atob(encoded)
  const bytes = Uint8Array.from(binary, byte => byte.charCodeAt(0))
  return URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }))
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export class AuthRequiredError extends ApiError {
  constructor(message = 'Sign in to continue.') {
    super(message, 401)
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
  if (response.status === 204) return null
  const data = await response.json().catch(() => null)
  if (response.status === 401) throw new AuthRequiredError(data?.error)
  if (!response.ok || !data) {
    throw new ApiError(data?.error || 'Unexpected response from the HomeTeX server.', response.status)
  }
  return data
}

function send(url, method, body) {
  return requestJson(url, { method, body: body === undefined ? undefined : JSON.stringify(body) })
}

export const listWorkspaces = async () => (await requestJson('/api/workspaces')).workspaces
export const getWorkspace = (id) => requestJson(`/api/workspaces/${encodeURIComponent(id)}`)
export const createWorkspace = (name) => send('/api/workspaces', 'POST', { name })
export const renameWorkspace = (id, name) => send(`/api/workspaces/${encodeURIComponent(id)}`, 'PATCH', { name })
export const deleteWorkspace = (id) => send(`/api/workspaces/${encodeURIComponent(id)}`, 'DELETE')
export const createProject = (workspaceId, name) =>
  send(`/api/workspaces/${encodeURIComponent(workspaceId)}/projects`, 'POST', { name })
export const getProject = async (id) => (await requestJson(`/api/projects/${encodeURIComponent(id)}`)).project
export const renameProject = (id, name) => send(`/api/projects/${encodeURIComponent(id)}`, 'PATCH', { name })
export const deleteProject = (id) => send(`/api/projects/${encodeURIComponent(id)}`, 'DELETE')
export const saveProjectContent = (id, content) => send(`/api/projects/${encodeURIComponent(id)}/content`, 'PUT', content)
export const compileProject = (content) => send('/api/compile', 'POST', content)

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

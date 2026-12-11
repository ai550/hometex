export async function requestJson(url, options = {}) {
  let response
  try {
    response = await fetch(url, {
      ...options,
      headers: options.body ? { 'Content-Type': 'application/json' } : undefined,
      credentials: 'same-origin',
      cache: 'no-store',
    })
  } catch {
    throw new Error('Could not reach the HomeTeX server.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    throw new Error(data?.error || 'Unexpected response from the HomeTeX server.')
  }
  return data
}

export function pdfObjectUrl(encoded) {
  const binary = atob(encoded)
  const bytes = Uint8Array.from(binary, byte => byte.charCodeAt(0))
  return URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }))
}

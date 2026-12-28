const CASE = '/incidents/SR-2026-091'
const KEY = 'apexmotion-token'

// sessionStorage: the token goes away when the tab closes.
export const getToken = () => sessionStorage.getItem(KEY)
export const setToken = (t) => (t ? sessionStorage.setItem(KEY, t) : sessionStorage.removeItem(KEY))

async function call(path, body) {
  const response = await fetch('/api' + path, {
    method: body ? 'POST' : 'GET',
    headers: { Authorization: `Bearer ${getToken()}`, ...(body && { 'Content-Type': 'application/json' }) },
    body: body && JSON.stringify(body),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : 'The request was not accepted'
    throw Object.assign(new Error(detail), { status: response.status })
  }
  return data
}

export const api = {
  me: () => call('/me'),
  latest: () => call(`${CASE}/investigations/latest`).catch((e) => { if (e.status === 404) return null; throw e }),
  investigate: (question) => call(`${CASE}/investigate`, { question }),
  proposals: () => call(`${CASE}/proposals`),
  propose: (action, id) => call(`${CASE}/proposals`, { action, investigation_id: id }),
  decide: (p, decision) => call(`/proposals/${p.id}/decision`, { decision, expected_version: p.version }),
  execute: (p) => call(`/proposals/${p.id}/execute`, { expected_version: p.version, payload_hash: p.payload_hash }),
  audit: () => call(`${CASE}/audit`),
}

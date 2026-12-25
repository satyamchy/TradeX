/// <reference types="vite/client" />
export type Row = Record<string, any>
const origin = import.meta.env.VITE_API_ORIGIN || ''
export const socketUrl = (origin || location.origin).replace(/^http/, 'ws') + '/api/v1/events'

export async function api(path: string, body?: Row): Promise<Row> {
  const r = await fetch(origin + '/api/v1/' + path, {
    credentials: 'include', cache: 'no-store',
    ...(body ? { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-TradeX': 'local' }, body: JSON.stringify(body) } : {})
  })
  if (r.status === 401 && path !== 'auth/login') window.dispatchEvent(new Event('signed-out'))
  if (r.status === 404 && ['watchlist','schedule','quotes','market'].includes(path)) {
    throw Error('Missing API route /api/v1/'+path+'. Check the API origin and restart the current TradeX backend.')
  }
  const data = await r.json()
  if (!r.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((issue:Row)=>[issue.loc?.slice(1).join('.'),issue.msg].filter(Boolean).join(' ')).join(' / ')
      : data.detail
    throw Error(typeof detail === 'string' ? detail : 'Check your inputs')
  }
  return data
}

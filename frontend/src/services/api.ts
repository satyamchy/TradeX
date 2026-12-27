/// <reference types="vite/client" />
export type Row = Record<string, any>
const origin = (import.meta.env.VITE_API_ORIGIN || '').trim().replace(/\/+$/, '')
export const socketUrl = (origin || location.origin).replace(/^http/, 'ws') + '/api/v1/events'

const reads=new Map<string,Promise<Row>>()
export function api(path:string,body?:Row):Promise<Row>{
  if (body && !['market','scan','quotes','broker/refresh','monitor/refresh','command/advance','signals','backtest','horizon','compare','command/backtest'].includes(path)) return request(path,body)
  const key=JSON.stringify([path,body])
  const pending=reads.get(key)
  if(pending)return pending
  const result=request(path,body).finally(()=>reads.delete(key))
  reads.set(key,result)
  return result
}
async function request(path: string, body?: Row): Promise<Row> {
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

export type Row = Record<string, any>
export async function api(path: string, body?: Row): Promise<Row> {
  const r = await fetch('/api/v1/' + path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-TradeX': 'local' }, body: JSON.stringify(body) } : {})
  const data = await r.json()
  if (!r.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((issue:Row)=>[issue.loc?.slice(1).join('.'),issue.msg].filter(Boolean).join(' · ')).join(' / ')
      : data.detail
    throw Error(typeof detail === 'string' ? detail : 'Check your inputs')
  }
  return data
}


import {useQuery, type QueryClient} from '@tanstack/react-query'
import type {Row} from '../services/api'

// Only local, visible workspace projections participate in Refresh view.
export function useManual({queryKey,queryFn,enabled=true}:{
  queryKey:unknown[],queryFn:()=>Promise<Row>,enabled?:boolean,retry?:boolean
}) {
  return useQuery({queryKey,queryFn,enabled:false,gcTime:Infinity,retry:false,meta:{view:enabled}})
}

export async function refreshView(client:QueryClient) {
  const queries=client.getQueryCache().findAll({
    predicate:q=>q.getObserversCount()>0 && q.meta?.view===true
  })
  await Promise.all(queries.map(q=>q.fetch(undefined,{cancelRefetch:false})))
}

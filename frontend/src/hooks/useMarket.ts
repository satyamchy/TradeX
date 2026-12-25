import {useQuery} from '@tanstack/react-query'
import {api, type Row} from '../services/api'

export function useMarket(params:Row) {
  return useQuery({queryKey:['market',params],enabled:false,retry:false,gcTime:Infinity,
    queryFn:()=>api('market',{...params,refresh:true})})
}

export function useWatch(watch:string[],source='AUTO') {
  const symbols=watch.filter(s=>s!=='DEMO')
  const quotes=useQuery({queryKey:['quotes',symbols],enabled:false,retry:false,gcTime:Infinity,
    queryFn:()=>api('quotes',{symbols,refresh:true})})
  const signals=useQuery({queryKey:['scan',watch,source],enabled:false,retry:false,gcTime:Infinity,
    queryFn:()=>api('scan',{symbols:watch,source,refresh:true})})
  return {quotes,signals}
}

import { useQuery } from '@tanstack/react-query'
import { api, type Row } from '../services/api'
export function useMarket(params: Row) {
    return useQuery({ queryKey: ['market', params], queryFn: () => api('market', params), refetchInterval: 32000, retry: false })
}

export function useWatch(watch: string[], scan: boolean) {
    const real = watch.filter(s => s !== 'DEMO')
    const quotes = useQuery({ queryKey: ['quotes', real], queryFn: () => api('quotes', { symbols: real }), enabled: !!real.length, refetchInterval: q => q.state.error || q.state.fetchStatus !== "idle" ? false : 6000, retry: false })
    const signals = useQuery({ queryKey: ['scan', watch], queryFn: () => api('scan', { symbols: watch }), enabled: scan && !!watch.length, refetchInterval: 60000, retry: false })
    return { quotes, signals }
}

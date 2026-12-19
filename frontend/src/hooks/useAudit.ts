import { useQuery } from '@tanstack/react-query'
import { api } from '../services/api'
export function useAudit() {
    return useQuery({ queryKey: ['activity'], queryFn: () => api('activity'), refetchInterval: 5000 })
}

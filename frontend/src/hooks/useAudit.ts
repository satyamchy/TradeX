import {useManual} from '../hooks/useManual'
import { api } from '../services/api'
export function useAudit() {
    return useManual({ queryKey: ['activity'], queryFn: () => api('activity') })
}

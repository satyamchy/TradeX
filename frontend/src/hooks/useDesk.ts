import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api } from '../services/api'

export function useDesk() {
  const client = useQueryClient()
  const [online, set] = useState(false)
  const query = useQuery({ queryKey: ['desk'], queryFn: () => api('snapshot'), refetchInterval: online ? false : 5000 })
  useEffect(() => {
    let done = false, timer: number, ws: WebSocket
    function connect() {
      ws = new WebSocket('ws://' + location.host + '/api/v1/events')
      ws.onmessage = e => {
        set(true)
        client.setQueryData(['desk'], JSON.parse(e.data))
        clearTimeout(timer)
        timer = window.setTimeout(() => ws.close(), 8000)
      }
      ws.onclose = () => {
        clearTimeout(timer)
        if (!done) {
          set(false)
          client.invalidateQueries({ queryKey: ['desk'] })
          timer = window.setTimeout(connect, 3000)
        }
      }
    }
    connect()
    return () => { done = true; clearTimeout(timer); ws.close() }
  }, [client])
  return { ...query, online }
}

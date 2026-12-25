import {useEffect, useRef, useState} from 'react'
import {useQuery, useQueryClient} from '@tanstack/react-query'
import {api, socketUrl} from '../services/api'

export function useDesk() {
  const client = useQueryClient()
  const socket = useRef<WebSocket | null>(null)
  const [online,setOnline] = useState(false)
  const [connecting,setConnecting] = useState(false)
  const query = useQuery({queryKey:['desk'],queryFn:()=>api('snapshot'),enabled:false,retry:false,gcTime:Infinity})
  function stop() {
    const ws = socket.current
    socket.current = null
    ws?.close()
    setConnecting(false)
    setOnline(false)
  }
  function start() {
    if (socket.current) return
    const ws = socket.current = new WebSocket(socketUrl)
    setConnecting(true)
    ws.onmessage = e => {
      if (socket.current !== ws) return
      setOnline(true)
      setConnecting(false)
      client.setQueryData(['desk'],JSON.parse(e.data))
    }
    ws.onclose = e => {
      if (socket.current !== ws) return
      socket.current = null
      setOnline(false)
      setConnecting(false)
      if (e.code===4401) window.dispatchEvent(new Event('signed-out'))
    }
  }
  useEffect(()=>()=>{ const ws=socket.current; socket.current=null; ws?.close() },[])
  return {...query,online,connecting,start,stop}
}

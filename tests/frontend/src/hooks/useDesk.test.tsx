// @vitest-environment jsdom
import {it,expect,vi} from 'vitest'
import {renderHook,act} from '@testing-library/react'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import {useDesk} from './useDesk'
import {api} from '../services/api'

it('requires explicit activation and never reconnects or polls',()=>{
 vi.useFakeTimers()
 const sockets:WebSocket[]=[]
 vi.stubGlobal('WebSocket',class {
   constructor(){sockets.push(this as unknown as WebSocket)}
   close(){}
 })
 vi.stubGlobal('fetch',vi.fn(async()=>Response.json({})))
 const client=new QueryClient()
 const hook=renderHook(useDesk,{wrapper:({children})=><QueryClientProvider client={client}>{children}</QueryClientProvider>})
 try{
  expect(fetch).not.toHaveBeenCalled()
  expect(sockets).toHaveLength(0)
  act(()=>{hook.result.current.start();hook.result.current.start()})
  expect(sockets).toHaveLength(1)
  act(()=>sockets[0].onmessage!(new MessageEvent('message',{data:'{"session":true}'})))
  expect(hook.result.current.online).toBe(true)
  act(()=>sockets[0].onclose!(new CloseEvent('close',{code:1006})))
  expect(hook.result.current.online).toBe(false)
  act(()=>vi.advanceTimersByTime(60000))
  expect(sockets).toHaveLength(1)
  expect(fetch).not.toHaveBeenCalled()
  act(()=>hook.result.current.start())
  expect(sockets).toHaveLength(2)
  act(()=>sockets[1].onmessage!(new MessageEvent('message',{data:'{"session":false}'})))
  expect(hook.result.current.online).toBe(true)
  expect(client.getQueryData(['desk'])).toEqual({session:false})
 }finally{
  hook.unmount()
  client.clear()
  vi.useRealTimers()
  vi.unstubAllGlobals()
 }
})

it('surfaces a transport timeout to callers',async()=>{
 vi.stubGlobal('fetch',vi.fn().mockRejectedValue(new DOMException('Timed out','TimeoutError')))
 try{await expect(api('snapshot')).rejects.toMatchObject({name:'TimeoutError'})}
 finally{vi.unstubAllGlobals()}
})

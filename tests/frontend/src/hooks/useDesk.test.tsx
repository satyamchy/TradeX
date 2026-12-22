// @vitest-environment jsdom
import {it,expect,vi} from 'vitest'
import {renderHook,act} from '@testing-library/react'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import {useDesk} from './useDesk'
import {api} from '../services/api'

it('recovers streaming after a dropped connection',()=>{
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
  act(()=>sockets[0].onmessage!(new MessageEvent('message',{data:'{"session":true}'})))
  expect(hook.result.current.online).toBe(true)
  act(()=>sockets[0].onclose!(new CloseEvent('close',{code:1006})))
  expect(hook.result.current.online).toBe(false)
  act(()=>vi.advanceTimersByTime(3000))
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

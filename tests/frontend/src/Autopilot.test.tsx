// @vitest-environment jsdom
import {afterEach,it,expect,vi} from 'vitest'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react'
import {CommandCenter} from './command/CommandCenter'

vi.mock('./Chart',()=>({Chart:()=>null}))
afterEach(()=>{cleanup();vi.unstubAllGlobals()})

it('requires an explicit click and schedules only paper for the displayed symbols',async()=>{
 const requests:RequestInit[]=[]
 vi.stubGlobal('fetch',async(_:string,options:RequestInit)=>{
  requests.push(options)
  return {ok:true,json:async()=>({id:'paper',status:'Running'})}
 })
 render(<QueryClientProvider client={new QueryClient()}><CommandCenter/></QueryClientProvider>)
 fireEvent.change(screen.getByLabelText('Autopilot NSE symbols'),{target:{value:'infy, tcs'}})
 expect(requests).toHaveLength(0)
 fireEvent.click(screen.getByText('Enable autopilot'))
 await waitFor(()=>expect(requests).toHaveLength(1))
 expect(JSON.parse(String(requests[0].body))).toMatchObject({
  action:'Autopilot',config:{mode:'PAPER',execution:'Automatic',watchlist:['INFY','TCS']}
 })
})

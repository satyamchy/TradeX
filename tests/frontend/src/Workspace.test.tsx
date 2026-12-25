// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import {MemoryRouter} from 'react-router-dom'
import AuthRoot from './Auth'
import {guides} from './helpContent'

it('offers a guide for each owner tab and preserves the manual ticket while browsing help',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>({
    ok:true,status:200,json:async()=>({id:'1',username:'test',role:'OWNER',controls:{trading:true,buying:true,selling:true,ai_analysis:true}})
  })))
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={['/trading']}><AuthRoot/></MemoryRouter></QueryClientProvider>)
  fireEvent.click(screen.getByText('Fetch existing session'))
  const trigger=await screen.findByRole('button',{name:'Help for Manual'})
  const dialog=document.querySelector('dialog')!
  dialog.showModal=()=>{dialog.open=true}
  dialog.close=()=>{dialog.open=false;fireEvent(dialog,new Event('close'))}
  const shares=screen.getByLabelText('Shares') as HTMLInputElement
  fireEvent.change(shares,{target:{value:'7'}})
  fireEvent.click(trigger)
  const topics=screen.getByLabelText('Help topic') as HTMLSelectElement
  expect(topics.value).toBe('/trading')
  expect(Array.from(topics.options,o=>o.value).sort()).toEqual(Object.keys(guides).filter(k=>!['/viewer','/login'].includes(k)).sort())
  fireEvent.change(topics,{target:{value:'/scanner'}})
  expect(screen.getByText(guides['/scanner'].purpose)).toBeTruthy()
  fireEvent.click(screen.getByLabelText('Close help'))
  expect(screen.getByLabelText('Shares')).toBe(shares)
  expect(shares.value).toBe('7')
  fireEvent.click(screen.getByRole('button',{name:'Help'}))
  expect(screen.getByText(guides['/trading'].purpose)).toBeTruthy()
})

vi.mock('./Chart',()=>({Chart:()=>null}))
vi.mock('./hooks/useDesk',()=>({useDesk:()=>({data:{
  account:{status:'Connected',Orders:[],Positions:[]},
  wallets:{DEMO:{symbol:'DEMO',events:[]},NSE:{symbol:'NSE'}},
  guardianExits:[{symbol:'ABC',action:'Loss approval required'}]
}})}))
afterEach(()=>{cleanup();vi.unstubAllGlobals()})

it.each([undefined, null, {trading:true}])('keeps Trading readable with unavailable controls %j',async controls=>{
  vi.stubGlobal('fetch',vi.fn(async()=>({
    ok:true,status:200,json:async()=>({id:'1',username:'test',role:'TRADER',controls})
  })))
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={['/trading']}><AuthRoot/></MemoryRouter></QueryClientProvider>)
  fireEvent.click(screen.getByText('Fetch existing session'))
  expect(await screen.findByRole('alert')).toBeTruthy()
  for (const name of ['BUY','SELL','Start automation']) {
    expect(screen.getByRole('button',{name}).hasAttribute('disabled')).toBe(true)
  }
  expect(screen.getByRole('button',{name:'Stop automation'}).hasAttribute('disabled')).toBe(false)
})

it('links the workflow, account tabs and saved profile switches',async()=>{
  const controls={trading:true,buying:true,selling:true,ai_analysis:true}
  const fetcher=vi.fn(async(path:string,options:RequestInit)=>({
    ok:true,status:200,json:async()=>options.method==='POST' && path.endsWith('/controls')
      ? {...controls,selling:false} : {id:'1',username:'test',role:'OWNER',controls}
  }))
  vi.stubGlobal('fetch',fetcher)
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><AuthRoot/></MemoryRouter></QueryClientProvider>)
  fireEvent.click(screen.getByText('Fetch existing session'))
  fireEvent.click(await screen.findByText('Sell a position'))
  fireEvent.click(screen.getByText('Validate'))
  expect(screen.getByText(/A net loss requires/)).toBeTruthy()
  expect(screen.getByText(/ABC · Loss approval required/)).toBeTruthy()
  fireEvent.click(screen.getByText('Orders & Funds'))
  fireEvent.click(screen.getByText('Funds'))
  expect(screen.getByText('Available balance')).toBeTruthy()
  fireEvent.click(screen.getByText('Settings'))
  expect(screen.getByText('User Management')).toBeTruthy()
  fireEvent.click(screen.getByText('Controls'))
  const toggle=screen.getByRole('switch',{name:'Stock selling'})
  fireEvent.click(toggle)
  await screen.findByText('Saved')
  expect(toggle.getAttribute('aria-checked')).toBe('false')
  expect(JSON.parse(String(fetcher.mock.calls.at(-1)?.[1].body))).toEqual({field:'selling',enabled:false})
})

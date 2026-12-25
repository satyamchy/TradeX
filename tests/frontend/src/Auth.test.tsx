// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import {HashRouter} from 'react-router-dom'
import AuthRoot from './Auth'

vi.mock('./Chart',()=>({Chart:()=>null}))
afterEach(()=>{cleanup();vi.unstubAllGlobals()})

it('requires login, hides unassigned viewer actions and clears the page on expiry',async()=>{
  const viewer={id:'test',role:'VIEWER',username:'test',dashboard_id:null}
  let active=false
  const fetcher=vi.fn(async (path:string,options:RequestInit)=>{
    expect(options.credentials).toBe('include')
    if(path.endsWith('/login')){
      expect(options.headers).toMatchObject({'X-TradeX':'local'})
      active=true
    }
    return {ok:active,status:active?200:401,json:async()=>active?viewer:{}}
  })
  vi.stubGlobal('fetch',fetcher)
  location.hash='/user-management'
  render(<QueryClientProvider client={new QueryClient()}><HashRouter><AuthRoot/></HashRouter></QueryClientProvider>)
  expect(fetcher).not.toHaveBeenCalled()
  fireEvent.change(await screen.findByLabelText('Username or email'),{target:{value:'test'}})
  fireEvent.change(screen.getByLabelText('Password'),{target:{value:'password'}})
  fireEvent.click(screen.getByText('Sign in'))
  expect(await screen.findByText('No dashboard assigned.')).toBeTruthy()
  expect(screen.queryByText('User Management')).toBeNull()
  expect(screen.queryByText('Trading')).toBeNull()
  expect(fetcher.mock.calls.map(c=>c[0])).toEqual(['/api/v1/auth/login','/api/v1/auth/me'])
  fireEvent(window,new Event('signed-out'))
  expect(await screen.findByText('Sign in')).toBeTruthy()
})

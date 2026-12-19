// @vitest-environment jsdom
import {afterEach,it,expect,vi} from 'vitest'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react'
import {Guardian} from './Guardian'
import type {Row} from './services/api'

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
function mount(extra:Row={}){
 const requests:Row[]=[]
 vi.stubGlobal('fetch',async(_:string,options:RequestInit)=>{
   if(options.body)requests.push(JSON.parse(String(options.body)))
   return {ok:true,json:async()=>({message:'Reviewed',rows:[]})}
 })
 const row={id:'one',symbol:'ABC',source:'Dhan · paper mirror',book:'Holdings',version:2,price:'110',
   average:'100',quantity:4,available:4,settings:{auto:false,interval:0},pending:[],...extra}
 render(<QueryClientProvider client={new QueryClient()}><Guardian rows={[row]} book="Holdings" account={{Holdings:[]}}/></QueryClientProvider>)
 return requests
}

it('requires a distinct approval action and submits only the issued reference',async()=>{
 const requests=mount({approval:{id:'loss-1',quantity:2,limit:'90',fees:'2',net:'-22',reason:'Cutoff'}})
 expect(screen.getByRole('alert').textContent).toContain('ABC')
 expect(screen.queryByText('Sell manually')).toBeNull()
 expect(requests).toHaveLength(0)
 fireEvent.click(screen.getByText('Approve loss exit'))
 await waitFor(()=>expect(requests).toHaveLength(1))
 expect(requests[0]).toMatchObject({position:'one',version:2,approval:'loss-1',action:'approve'})
 expect(requests[0].limit).toBeUndefined()
})

it('blocks selling while an order is pending',()=>{
 mount({blocked:'Pending broker sell',pending:[{orderStatus:'PART_TRADED'}]})
 expect(screen.getByText('PART_TRADED')).toBeTruthy()
 expect((screen.getByText('Sell manually') as HTMLButtonElement).disabled).toBe(true)
})

it('analysis and saving a target are separate from selling',async()=>{
 const requests=mount()
 fireEvent.click(screen.getByText('Analyse now'))
 await screen.findByText('Reviewed')
 fireEvent.change(screen.getByLabelText('Target ₹'),{target:{value:'120'}})
 fireEvent.click(screen.getByLabelText('Enable auto exit'))
 fireEvent.click(screen.getByText('Save settings'))
 await waitFor(()=>expect(requests).toHaveLength(2))
 expect(requests[0].action).toBe('analyse')
 expect(requests[1]).toMatchObject({action:'save',rules:{auto:true,target:'120'}})
})

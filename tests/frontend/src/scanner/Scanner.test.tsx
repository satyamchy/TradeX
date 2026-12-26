// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import Scanner from './Scanner'
import type {Row} from '../services/api'

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
vi.mock('../Chart',()=>({Chart:()=> <div>Test candles</div>}))

function mount(noMatches=false,count=1){
 const defaults={mode:'AUTOMATIC',provider:'Yahoo',horizon:'INTRADAY',universe:'Nifty 100',symbols:[],minutes:5,
   weights:{volume:100},momentum:true,unusual:false,aboveVwap:true,bullish:true,strongSector:true,forward:0}
 const scan={id:'trial',config:defaults,stage:'Finished',events:['Ranking stocks'],selected:noMatches?0:1,
   status:noMatches?'NO_MATCHES':'COMPLETED'}
 const row:Row={rank:1,symbol:'AAA',selected:!noMatches,reason:'Volume check',price:200,conditions:{},breakdown:{},scanId:'trial'}
 const calls:Row[]=[]
 vi.stubGlobal('fetch',async (path:string,options?:RequestInit)=>{
   const key=path.replace('/api/v1/','')
   if(options?.body)calls.push({key,body:JSON.parse(String(options.body))})
   if(key==='scanner/forward-to-analysis'){
     row.module2='Completed'
     row.analysis={id:'module-two-test',direction:'NEUTRAL',reports:{market:'Local research report'}}
   }
   const mocks:Row={'scanner/strategies':{defaults},'scanner/universes':{rows:['Nifty 100','Watchlist']},
    'scanner/history':{rows:[]},'scanner/profiles':{profiles:{}},'scanner/run':scan,
    'scanner/trial/status':scan,'scanner/trial/results':{scan,rows:Array.from({length:count},(_,i)=>i?{...row,rank:i+1,symbol:'STOCK'+(i+1)}:row)},'scanner/trial/results/AAA':{bars:[]},
    'scanner/forward-to-analysis':{rows:[row]},'stocks/search?q=Alpha':{rows:[{symbol:'AAA',company:'Alpha Corp'}]}}
   return {ok:true,json:async()=>structuredClone(mocks[key])}
 })
 const client=new QueryClient({defaultOptions:{queries:{retry:false}}})
 render(<QueryClientProvider client={client}><Scanner/></QueryClientProvider>)
 fireEvent.click(screen.getByText('Fetch scanner settings'))
 return calls
}

it('searches by company, runs hybrid scan and submits the shortlist',async()=>{
 const calls=mount()
 fireEvent.change(await screen.findByPlaceholderText('Search company or NSE symbol'),{target:{value:'Alpha'}})
 fireEvent.click(screen.getByText('Search'))
 fireEvent.click(await screen.findByText('AAA · Alpha Corp'))
 fireEvent.click(screen.getByText('Run scanner'))
 fireEvent.click(await screen.findByLabelText('Select AAA'))
 fireEvent.click(screen.getByText('Analyse selected (1)'))
 await waitFor(()=>expect(calls.length).toBe(2))
 expect(calls[0].body).toMatchObject({mode:'HYBRID',symbols:['AAA'],universe:'Nifty 100'})
 expect(calls[1].body).toEqual({id:'trial',symbols:['AAA']})
 fireEvent.click(await screen.findByText('AAA'))
 expect(await screen.findByText('Local research report')).toBeTruthy()
})

it('sends the selected horizon, event discovery and paper cap',async()=>{
 const calls=mount()
 fireEvent.change(await screen.findByLabelText(/Research horizon/),{target:{value:'SHORT_TERM'}})
 fireEvent.click(screen.getByLabelText('News and events'))
 fireEvent.change(screen.getByLabelText('Total capital cap (INR)'),{target:{value:'5000'}})
 fireEvent.click(screen.getByText('Run scanner'))
 await waitFor(()=>expect(calls[0]?.body).toMatchObject({horizon:'SHORT_TERM',minutes:15,news:true,capitalLimit:5000}))
})

it('opens rejected rows when no matches qualify',async()=>{
 mount(true)
 fireEvent.click(await screen.findByText('Run scanner'))
 expect(await screen.findByText('Volume check')).toBeTruthy()
 expect(screen.queryByLabelText('Select AAA')).toBeNull()
})

it('shows 50 results per page and resets the page on search',async()=>{
 mount(true,51)
 fireEvent.click(await screen.findByText('Run scanner'))
 expect(await screen.findByText('STOCK50')).toBeTruthy()
 expect(screen.queryByText('STOCK51')).toBeNull()
 fireEvent.click(screen.getByText('Next'))
 expect(screen.getByText('STOCK51')).toBeTruthy()
 fireEvent.change(screen.getByPlaceholderText('Stock, sector or reason'),{target:{value:'AAA'}})
 expect(screen.getByText('AAA')).toBeTruthy()
})

it('coalesces explicit results requests without polling',async()=>{
 const config={mode:'AUTOMATIC',provider:'Yahoo',minutes:5,symbols:[],weights:{}}
 const scan={id:'slow',status:'RUNNING',config,events:[],started:'2026-01-01'}
 let resolve!:(s:Row)=>void
 const pending=new Promise<Row>(done=>{resolve=done})
 let requests=0
 vi.stubGlobal('fetch',async(path:string)=>{
   if(path.endsWith('/results')){
     requests++
     return {ok:true,json:()=>pending}
   }
   return {ok:true,json:async()=>({defaults:config,rows:path.endsWith('/history')?[scan]:[]})}
 })
 const client=new QueryClient()
 render(<QueryClientProvider client={client}><Scanner/></QueryClientProvider>)
 fireEvent.click(screen.getByText('Fetch scanner settings'))
 await waitFor(()=>expect(requests).toBe(1))
 fireEvent.click(screen.getByText('Refresh results'))
 await new Promise(done=>setTimeout(done,1600))
 expect(requests).toBe(1)
 resolve({scan:{...scan,status:'COMPLETED',stage:'Finished'},rows:[]})
 await screen.findByText(/Finished/)
 await new Promise(done=>setTimeout(done,1600))
 expect(requests).toBe(1)
},10000)

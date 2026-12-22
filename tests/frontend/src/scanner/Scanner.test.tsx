// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import Scanner from './Scanner'
import type {Row} from '../services/api'

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
vi.mock('../Chart',()=>({Chart:()=> <div>Test candles</div>}))

function mount(noMatches=false){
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
    'scanner/trial/status':scan,'scanner/trial/results':{scan,rows:[row]},'scanner/trial/results/AAA':{bars:[]},
    'scanner/forward-to-analysis':{rows:[row]},'stocks/search?q=Alpha':{rows:[{symbol:'AAA',company:'Alpha Corp'}]}}
   return {ok:true,json:async()=>structuredClone(mocks[key])}
 })
 const client=new QueryClient({defaultOptions:{queries:{retry:false}}})
 render(<QueryClientProvider client={client}><Scanner/></QueryClientProvider>)
 return calls
}

it('searches by company, runs hybrid scan and submits the shortlist',async()=>{
 const calls=mount()
 fireEvent.change(await screen.findByPlaceholderText('Search company or NSE symbol'),{target:{value:'Alpha'}})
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

it('opens rejected rows when no matches qualify',async()=>{
 mount(true)
 fireEvent.click(await screen.findByText('Run scanner'))
 expect(await screen.findByText('Volume check')).toBeTruthy()
 expect(screen.queryByLabelText('Select AAA')).toBeNull()
})

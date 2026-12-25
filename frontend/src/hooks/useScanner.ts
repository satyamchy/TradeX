import {useState} from 'react'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {api,type Row} from '../services/api'

function useRead(path:string){
  return useQuery({queryKey:['scanner',path],queryFn:()=>api(path),enabled:false,gcTime:Infinity,retry:false})
}
export function useSearch(term:string){
  return useRead('stocks/search?q='+encodeURIComponent(term.trim()))
}
export function useCandles(id:string,symbol:string){
  return useRead('scanner/'+id+'/results/'+encodeURIComponent(symbol))
}
export function useScanner(live?:Row){
  const client=useQueryClient()
  const [chosen,choose]=useState('')
  const [message,tell]=useState('')
  const settings=useRead('scanner/strategies')
  const universes=useRead('scanner/universes')
  const profiles=useRead('scanner/profiles')
  const history=useRead('scanner/history')
  const id=chosen||live?.id||history.data?.rows[0]?.id
  const results=useRead('scanner/'+id+'/results')
  const known=history.data?.rows.find((r:Row)=>r.id===id)
  const current=results.data?.scan??known??(live?.id===id?live:undefined)
  const busy=current?.status==='RUNNING'
  const refresh=useMutation({mutationFn:async()=>{
    const options={cancelRefetch:false}
    const [, , , h]=await Promise.all([settings,universes,profiles,history].map(q=>q.refetch(options)))
    const key=id||h.data?.rows[0]?.id
    if(key){
      const path='scanner/'+key+'/results'
      await client.fetchQuery({queryKey:['scanner',path],queryFn:()=>api(path),staleTime:0,retry:false})
    }
  }})
  const action=useMutation({
    mutationFn:({path,body}:{path:string,body:Row})=>api('scanner/'+path,body),
    onMutate:()=>tell(''),
    onSuccess:(value,{path})=>{
      if(path==='run'){
        client.setQueryData(['scanner','scanner/'+value.id+'/results'],{scan:value,rows:[]})
        choose(value.id)
        if(value.status==='RUNNING')tell('Scan started. Refresh results to check progress.')
        else {
          const path='scanner/'+value.id+'/results'
          void client.fetchQuery({queryKey:['scanner',path],queryFn:()=>api(path),staleTime:0,retry:false}).catch(e=>tell(e.message))
        }
      }else if(path==='profiles'){
        client.setQueryData(['scanner','scanner/profiles'],value)
        tell('Profile saved')
      }else if(path==='forward-to-analysis'){
        client.setQueryData(['scanner','scanner/'+id+'/results'],(old:Row)=>({
          ...old,rows:old.rows.map((r:Row)=>value.rows.find((item:Row)=>item.symbol===r.symbol)??r)
        }))
        tell(value.rows.map((r:Row)=>r.symbol+' · '+r.module2).join(' / '))
      }else tell(value.status)
    },
    onError:e=>tell(e.message)
  })
  const send=(path:string,body:Row={})=>action.mutate({path,body})
  return {defaults:settings.data?.defaults,universes:universes.data?.rows,profiles:profiles.data?.profiles||{},
    error:settings.error||universes.error||refresh.error||results.error||profiles.error||history.error,
    history:history.data?.rows||[],current,rows:results.data?.rows||[],busy,pending:action.isPending||refresh.isPending,message,
    choose:(key:string)=>{choose(key);tell('')},refresh:()=>{if(!refresh.isPending)refresh.mutate()},
    run:(config:Row)=>send('run',{...config,refresh:true}),stop:()=>send(id+'/stop'),
    save:(name:string,config:Row)=>send('profiles',{name,config}),
    forward:(symbols:string[])=>send('forward-to-analysis',{id,symbols})}
}

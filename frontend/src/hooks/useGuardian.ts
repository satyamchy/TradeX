import {useManual} from '../hooks/useManual'
import {useMutation,useQueryClient} from '@tanstack/react-query'
import {api,type Row} from '../services/api'

export function useGuardian(){
 const client=useQueryClient()
 return useMutation({
   mutationFn:(body:Row)=>api('guardian',{...body,key:crypto.randomUUID()}),
   onSettled:()=>{
     client.invalidateQueries({queryKey:['desk']})
     client.invalidateQueries({queryKey:['guardianHistory']})
   }
 })
}

export function useGuardianHistory(id:string){
 return useManual({queryKey:['guardianHistory',id],enabled:!!id,
  queryFn:()=>api('guardian/history?position='+encodeURIComponent(id))})
}
